"""Downloads that use several connections, but only as many as the network carries.

Several connections are faster when the server limits each of them. On a slow network
they only compete with each other, and with whatever else the player is doing. So every
download starts with one, and gets more only while they are worth it.

No Qt and no Anki here. Callbacks are called from the thread that started the download.
"""

import re
import threading
import time
from collections import deque
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextlib import closing
from pathlib import Path
from typing import Callable, Optional

import requests

MAX_CONNECTIONS = 8

# A large file gets more connections while each of them carries this many bytes per
# second, and fewer when they carry less than half of it.
SPEED_PER_CONNECTION = 1024 * 1024
# At this speed all sprites take seconds, and more connections only cost computing time.
FAST_ENOUGH = 50 * 1024 * 1024
# Added connections have to make the download this much faster, or they go again. One
# connection can fill a whole network, and others would only take from the player's.
USEFUL = 1.25
MEASURE_SECONDS = 1.0
# A connection without work helps with the piece that needs the most time, unless that
# is over sooner than connecting would be worth. It takes over half of a large piece.
# A small one, or one whose connection stalls, is downloaded twice: the first one wins.
WORTH_SECONDS = 3.0
STALLED_SECONDS = 1.5
LARGE_PIECE = 2 * 1024 * 1024

# Small files get another connection after every connection had one that took less than
# this. A longer one fills the network by itself, so nothing else starts until it is done.
FILE_SECONDS = 1.0

_CHUNK = 128 * 1024
_TIMEOUT = 30
# With other connections at work there is no reason to wait that long for one of them.
_TIMEOUT_WITH_OTHERS = 10
_TRIES = 3
# Once part of the file is here, starting over costs more than waiting: 31 seconds
# are enough to join a network again.
_TRIES_WITH_DATA = 6
_FIRST_WAIT = 1.0  # seconds, twice as long after each failure


class Cancelled(Exception):
    """The player stopped the download."""


class DownloadError(Exception):
    """The server or the network failed. Another server may still work."""


class DiskError(Exception):
    """The file could not be saved. Another server would not help."""


class _Interrupted(Exception):
    """A connection ended early. It can go on where it stopped."""


class _FileChanged(Exception):
    """The server has another version of the file by now, so the pieces don't fit."""


class _NotNeeded(Exception):
    """The download is as fast without this connection."""


class _Piece:
    """Part of the file. ``end`` is None as long as the size is unknown."""

    def __init__(self, position: int, end: Optional[int]):
        self.position = position
        self.end = end
        self.connections = 0
        self.begin()

    def begin(self) -> None:
        self._from = self.position
        self._since = self.moved_at = time.monotonic()

    def stalled(self) -> bool:
        return time.monotonic() - self.moved_at >= STALLED_SECONDS

    def seconds_left(self) -> float:
        """At the speed so far, or 0 when it is too early to tell."""
        seconds = time.monotonic() - self._since
        if self.stalled():
            return float("inf")
        if seconds < MEASURE_SECONDS or self.position == self._from:
            return 0
        return (self.end - self.position) * seconds / (self.position - self._from)


class _FileDownload:
    def __init__(self, url: str, target: Path, limit: int):
        self.url = url
        self.target = target
        self.size = 0
        self.received = 0
        self.sha256 = None
        self._identity = None
        self._answered = False
        self._resumable = False
        self._error = None
        # Set when the file is complete, and when the download failed or was cancelled.
        self._over = threading.Event()
        # Guards everything below, the pieces and the file. Nothing is written once
        # _over is set, so a connection that still waits for data can be left behind.
        self._lock = threading.Lock()
        self._file = None
        self._pieces = [_Piece(0, None)]  # the unfinished ones
        self._connections = 0
        # The connections that received data since the last measurement, and how many of
        # them have to go.
        self._busy = set()
        self._leaving = 0
        self._limit = limit
        # The speed and the busy connections from before some were added, until it is
        # clear whether that helped.
        self._before = None
        self._all_busy = False
        self._plain = False

    # ---- on the thread that started the download -----------------------------

    def run(self, progress, is_cancelled) -> None:
        try:
            with open(self.target, "wb") as self._file:
                try:
                    self._watch(progress, is_cancelled)
                finally:
                    with self._lock:
                        self._over.set()
        except OSError as error:
            raise DiskError(str(error)) from error
        if self._error is not None:
            raise self._error
        progress(self.received, self.size)

    def _watch(self, progress, is_cancelled) -> None:
        self._connect()
        measured_at, measured = time.monotonic(), 0
        while not self._over.wait(0.1):
            if is_cancelled():
                raise Cancelled
            progress(self.received, self.size)
            now = time.monotonic()
            if not measured:
                # The time before the first byte says nothing about the speed.
                measured_at, measured = now, self.received
            elif now - measured_at >= MEASURE_SECONDS:
                speed = (self.received - measured) / (now - measured_at)
                measured_at, measured = now, self.received
                for _ in range(self._adjust(speed)):
                    self._connect()

    def _connect(self) -> None:
        with self._lock:
            self._connections += 1
        threading.Thread(target=self._work, name="download", daemon=True).start()

    def _adjust(self, speed: float) -> int:
        """Return how many connections to add at this speed, or tell some to leave."""
        with self._lock:
            # Those without data don't count. They are not what fills the network.
            busy = len(self._busy)
            self._busy.clear()
            self._leaving = 0
            if speed < busy * SPEED_PER_CONNECTION / 2:
                self._leaving = busy - max(1, busy // 2)
                self._before = None
                return 0
            if self._before is not None:
                if busy < self._connections or not self._all_busy:
                    # Wait for a measurement that all of them were part of.
                    self._all_busy = busy >= self._connections
                    return 0
                speed_before, busy_before = self._before
                self._before = None
                if speed < speed_before * USEFUL:
                    self._limit = busy_before
                    self._leaving = max(0, busy - busy_before)
                    return 0
            if not self._resumable or not (
                busy * SPEED_PER_CONNECTION <= speed < FAST_ENOUGH
            ):
                return 0
            more = min(busy * 2, self._limit) - self._connections
            if more <= 0:
                return 0
            self._before, self._all_busy = (speed, busy), False
            return more

    # ---- on the threads of the connections -----------------------------------

    def _work(self) -> None:
        failures = 0
        try:
            while (piece := self._next_piece()) is not None:
                before = piece.position
                try:
                    self._fetch(piece)
                    failures = 0
                except _NotNeeded:
                    return
                except _Interrupted as error:
                    refused = isinstance(error.__cause__, requests.HTTPError)
                    if self._leave_to_others(refused):
                        return
                    if piece.position > before:
                        failures = 0
                    failures += 1
                    keeps_data = self._resumable and self.received
                    tries = _TRIES_WITH_DATA if keeps_data else _TRIES
                    if failures >= tries:
                        raise DownloadError(str(error)) from error
                    if failures == tries - 1 and not self._answered:
                        # Some proxies refuse requests for part of a file.
                        self._plain = True
                    self._over.wait(_FIRST_WAIT * 2 ** (failures - 1))
                finally:
                    with self._lock:
                        piece.connections -= 1
        except OSError as error:
            self._fail(DiskError(str(error)))
        except Exception as error:
            self._fail(error)

    def _fail(self, error: Exception) -> None:
        with self._lock:
            if not self._over.is_set():
                self._error = error
                self._over.set()

    def _leave(self) -> bool:
        """End this connection, unless it is the last one. Needs the lock."""
        if self._connections == 1:
            return False
        self._connections -= 1
        self._busy.discard(threading.get_ident())
        return True

    def _leave_to_others(self, refused: bool) -> bool:
        """The last connection has to try again by itself."""
        with self._lock:
            if not self._leave():
                return False
            if refused:
                # The server doesn't want this many.
                self._limit = self._connections
            return True

    def _next_piece(self) -> Optional[_Piece]:
        """Wait until there is something to do. None when the download is over."""
        while not self._over.is_set():
            with self._lock:
                piece = next((one for one in self._pieces if not one.connections), None)
                if piece is not None:
                    piece.begin()
                else:
                    piece = self._piece_to_help()
                if piece is not None:
                    piece.connections += 1
                    return piece
            self._over.wait(0.1)
        return None

    def _piece_to_help(self) -> Optional[_Piece]:
        if not self._resumable or not self._pieces:
            return None
        slowest = max(self._pieces, key=_Piece.seconds_left)
        if slowest.seconds_left() < WORTH_SECONDS:
            return None
        left = slowest.end - slowest.position
        if left >= LARGE_PIECE and not slowest.stalled():
            half = _Piece(slowest.end - left // 2, slowest.end)
            slowest.end = half.position
            self._pieces.append(half)
            return half
        return slowest if slowest.connections == 1 else None

    def _fetch(self, piece: _Piece) -> None:
        """Download the piece, or what the others leave of it."""
        with self._lock:
            # A server without ranges sends the whole file again.
            position, end = piece.position if self._resumable else 0, piece.end
            alone = self._connections == 1
        headers = {"Accept-Encoding": "identity"}
        if not self._plain:
            last = "" if end is None else end - 1
            headers["Range"] = f"bytes={position}-{last}"
        try:
            response = requests.get(
                self.url,
                headers=headers,
                stream=True,
                timeout=_TIMEOUT if alone else _TIMEOUT_WITH_OTHERS,
            )
        except (requests.RequestException, OSError) as error:
            raise _Interrupted(str(error)) from error
        with closing(response):
            try:
                response.raise_for_status()
            except requests.HTTPError as error:
                raise _Interrupted(str(error)) from error
            position = self._check(response, piece, position)
            for data in _chunks(response):
                if not self._save(piece, position, data):
                    return
                position += len(data)
        with self._lock:
            if piece.end is None:
                self._finish(piece)
            elif piece.position < piece.end:
                raise _Interrupted("The connection was closed early.")

    def _check(self, response, piece: _Piece, position: int) -> int:
        """Make sure that the answer belongs to the same file, and return where in the
        file it starts."""
        headers = response.headers
        partial = response.status_code == 206
        size = int(headers.get("Content-Length") or 0)
        if partial:
            part = re.fullmatch(
                r"bytes (\d+)-\d+/(\d+)", headers.get("Content-Range", "").strip()
            )
            if part is None or int(part[1]) != position:
                raise _Interrupted("The server sent another part of the file.")
            size = int(part[2])
        # Hugging Face names the file's SHA-256 when it redirects to it.
        linked = "".join(
            one.headers.get("X-Linked-ETag", "") for one in response.history
        )
        found = re.search(r"[0-9a-f]{64}", linked.lower())
        sha256 = found[0] if found else None
        identity = sha256 or headers.get("ETag")
        with self._lock:
            if self._over.is_set():
                return position
            if self._answered and self._resumable:
                if (partial, size, identity) != (True, self.size, self._identity):
                    raise _FileChanged
                return position
            # The first answer. Without ranges every answer is, as each one is the
            # whole file again.
            self._answered = True
            self._resumable = partial
            self.size, self.sha256, self._identity = size, sha256, identity
            self.received = piece.position = 0
            piece.end = size or None
            self._file.truncate(size)
            return 0

    def _save(self, piece: _Piece, position: int, data: bytes) -> bool:
        """Write what is new, and return whether the piece needs more."""
        with self._lock:
            if self._over.is_set() or piece not in self._pieces:
                return False
            if self._leaving > 0 and self._leave():
                self._leaving -= 1
                raise _NotNeeded
            self._busy.add(threading.get_ident())
            # Another connection may have saved the first part of this already.
            stop = None if piece.end is None else piece.end - position
            data = data[piece.position - position : stop]
            if data:
                self._file.seek(piece.position)
                self._file.write(data)
                piece.position += len(data)
                piece.moved_at = time.monotonic()
                self.received += len(data)
            if piece.position == piece.end:
                self._finish(piece)
                return False
            return True

    def _finish(self, piece: _Piece) -> None:
        if piece in self._pieces:
            self._pieces.remove(piece)
        if not self._pieces:
            self._over.set()


def _chunks(response):
    """The data, with every network error as _Interrupted. Others are the disk's."""
    try:
        yield from response.iter_content(_CHUNK)
    except Exception as error:
        raise _Interrupted(str(error)) from error


def download_file(
    url: str,
    target: Path,
    progress: Callable[[int, int], None] = lambda received, size: None,
    is_cancelled: Callable[[], bool] = lambda: False,
) -> Optional[str]:
    """Download one large file, and return the SHA-256 that the server names for it.

    ``progress(received, size)`` is called about ten times per second. The size is 0
    when the server doesn't tell. Raises Cancelled, DownloadError or DiskError, and
    leaves the unfinished file to the caller.
    """
    # A second try uses one connection, in case the pieces themselves are the problem:
    # some proxies answer a request for part of a file with all of it.
    for limit in (MAX_CONNECTIONS, 1, 1):
        download = _FileDownload(url, target, limit)
        try:
            download.run(progress, is_cancelled)
            return download.sha256
        except _FileChanged:
            continue
    raise DownloadError("The file on the server keeps changing.")


def download_files(
    files: list[tuple[str, Path]],
    saved: Callable[[int], None] = lambda count: None,
    is_cancelled: Callable[[], bool] = lambda: False,
) -> None:
    """Download many small files, given as ``(url, target)``.

    ``saved(count)`` means that the first ``count`` files are in place. They can arrive
    in another order. Raises Cancelled, or DownloadError with the target that failed.
    """
    stop = threading.Event()
    local = threading.local()
    sessions = []

    def fetch(url, target):
        if not hasattr(local, "session"):
            local.session = requests.Session()
            sessions.append(local.session)
        for _attempt in range(_TRIES):
            if stop.is_set():
                raise Cancelled
            try:
                data = bytearray()
                with local.session.get(url, timeout=15, stream=True) as response:
                    response.raise_for_status()
                    for chunk in response.iter_content(16 * 1024):
                        if stop.is_set():
                            raise Cancelled
                        data += chunk
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
                return
            except Exception:
                stop.wait(_FIRST_WAIT)
        raise DownloadError(target)

    waiting = deque(enumerate(files))
    running, done = {}, set()
    count, wanted, quick = 0, 1, 0
    pool = ThreadPoolExecutor(MAX_CONNECTIONS)
    try:
        while waiting or running:
            if is_cancelled():
                raise Cancelled
            now = time.monotonic()
            if any(now - started >= FILE_SECONDS for _, started in running.values()):
                wanted, quick = 1, 0
            while waiting and len(running) < wanted:
                index, file = waiting.popleft()
                running[pool.submit(fetch, *file)] = index, now
            for future in wait(running, 0.1, FIRST_COMPLETED).done:
                future.result()
                index, started = running.pop(future)
                done.add(index)
                if time.monotonic() - started < FILE_SECONDS:
                    quick += 1
                    if quick >= wanted:
                        wanted, quick = min(wanted + 1, MAX_CONNECTIONS), 0
            before = count
            while count in done:
                count += 1
            if count > before:
                saved(count)
    finally:
        stop.set()
        pool.shutdown()
        for session in sessions:
            session.close()
