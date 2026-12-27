"""Downloads over several connections, against a real server on this computer."""

import random
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from Ankimon.pyobj import downloads

DATA = random.Random(1).randbytes(3_000_000)
BLOCK = 16384


def download(server, target, progress=lambda *_now: None, seconds=20):
    """With a deadline, so that a download that never ends fails its test."""
    end = time.monotonic() + seconds
    return downloads.download_file(
        server.url, target, progress, lambda: time.monotonic() > end
    )


class Server:
    """Serves ``data`` for every path. The attributes change how it behaves."""

    def __init__(self):
        self.data = DATA
        self.version = "1"
        self.ranges = True
        self.pause = 0.0  # after every 64 KB
        self.shared = False  # one limit for all connections together
        self.whole_first = 0  # how many answers ignore the range
        self.only_plain = False  # it refuses requests with a range
        self.wrong_part = 0  # how many answers start somewhere else
        self.unknown_size = False
        self.cut_after = 0  # bytes until it closes the connection
        self.cuts = 0  # how often it still does that
        self.stalls = 0  # how many extra connections get no data for 4 seconds
        self.most_allowed = 99  # it refuses more connections than this
        self.redirect_sha256 = ""
        self.asked = []  # the Range header of every request
        self.refused = self.sent = self.open = self.most_open = 0
        self.lock = threading.Lock()
        self.line = threading.Lock()
        server = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *_args):
                pass

            def do_GET(self):
                server.answer(self)

        self.http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.http.daemon_threads = True
        self.url = f"http://127.0.0.1:{self.http.server_port}/sprites.zip"
        threading.Thread(target=self.http.serve_forever, daemon=True).start()

    def answer(self, request):
        request.close_connection = True
        if self.redirect_sha256 and request.path != "/file":
            request.send_response(302)
            request.send_header("Location", "/file")
            request.send_header("X-Linked-ETag", f'"{self.redirect_sha256}"')
            request.send_header("Content-Length", "0")
            request.end_headers()
            return
        with self.lock:
            self.asked.append(request.headers.get("Range"))
            self.open += 1
            self.most_open = max(self.most_open, self.open)
            refuse = self.open > self.most_allowed
            refuse |= self.only_plain and "Range" in request.headers
            self.refused += refuse
        try:
            if refuse:
                request.send_error(503)
                return
            self.send(request)
        except OSError:
            pass  # The other side has what it needs.
        finally:
            with self.lock:
                self.open -= 1

    def send(self, request):
        data = self.data
        part = re.match(r"bytes=(\d+)-(\d*)", request.headers.get("Range", ""))
        whole, wrong = self.whole_first, self.wrong_part
        self.whole_first = max(0, whole - 1)
        if part and self.ranges and not whole:
            start, end = int(part[1]), int(part[2] or len(data) - 1) + 1
            self.wrong_part = max(0, wrong - 1)
            start += bool(wrong)
            request.send_response(206)
            request.send_header("Content-Range", f"bytes {start}-{end - 1}/{len(data)}")
        else:
            start, end = 0, len(data)
            request.send_response(200)
        if not self.unknown_size:
            request.send_header("Content-Length", str(end - start))
        request.send_header("ETag", f'"{self.version}"')
        request.end_headers()
        with self.lock:
            stall = self.stalls and start
            self.stalls -= bool(stall)
        if stall:
            time.sleep(4)
        for position in range(start, end, BLOCK):
            with self.lock:
                cut = self.cuts and position - start >= self.cut_after
                self.cuts -= bool(cut)
            if cut:
                return
            block = data[position : min(position + BLOCK, end)]
            request.wfile.write(block)
            with self.lock:
                self.sent += len(block)
            if self.shared:
                with self.line:
                    time.sleep(self.pause * BLOCK / 65536)
            else:
                time.sleep(self.pause * BLOCK / 65536)


@pytest.fixture
def server(monkeypatch):
    # The same decisions as for a large file, in a fraction of the time.
    monkeypatch.setattr(downloads, "MEASURE_SECONDS", 0.05)
    monkeypatch.setattr(downloads, "LARGE_PIECE", 300_000)
    monkeypatch.setattr(downloads, "WORTH_SECONDS", 0.1)
    monkeypatch.setattr(downloads, "SPEED_PER_CONNECTION", 100_000)
    monkeypatch.setattr(downloads, "_FIRST_WAIT", 0.01)
    monkeypatch.setattr(downloads, "_CHUNK", BLOCK)
    server = Server()
    yield server
    server.http.shutdown()
    server.http.server_close()
    for one in threading.enumerate():
        if one.name == "download":
            one.join(5)
            assert not one.is_alive()


def test_a_fast_network_gets_several_connections(server, tmp_path):
    server.pause = 0.02
    seen = []
    target = tmp_path / "file"
    download(server, target, lambda *now: seen.append(now))
    assert target.read_bytes() == DATA
    assert 1 < server.most_open <= downloads.MAX_CONNECTIONS
    assert seen[-1] == (len(DATA), len(DATA))
    assert seen == sorted(seen)


def test_a_slow_network_gets_one_request_for_the_whole_file(
    server, tmp_path, monkeypatch
):
    monkeypatch.setattr(downloads, "SPEED_PER_CONNECTION", 10**12)
    server.pause = 0.01
    download(server, tmp_path / "file")
    assert (tmp_path / "file").read_bytes() == DATA
    assert server.asked == ["bytes=0-"]


def test_a_very_fast_connection_needs_no_help(server, tmp_path, monkeypatch):
    monkeypatch.setattr(downloads, "FAST_ENOUGH", 1)
    server.pause = 0.01
    download(server, tmp_path / "file")
    assert server.asked == ["bytes=0-"]


def test_connections_leave_when_the_network_slows_down(server, tmp_path, monkeypatch):
    server.pause = 0.05

    def progress(received, _size):
        if server.open >= 4:
            monkeypatch.setattr(downloads, "SPEED_PER_CONNECTION", 10**12)
        if downloads.SPEED_PER_CONNECTION == 10**12:
            left.append(server.open)

    left = []
    download(server, tmp_path / "file", progress)
    assert (tmp_path / "file").read_bytes() == DATA
    assert left[0] >= 4 and left.count(1) > 3


@pytest.mark.parametrize("several", [True, False])
def test_a_cut_connection_goes_on_where_it_stopped(
    server, tmp_path, monkeypatch, several
):
    if not several:
        monkeypatch.setattr(downloads, "SPEED_PER_CONNECTION", 10**12)
    server.pause = 0.005
    server.cut_after, server.cuts = 200_000, 10
    download(server, tmp_path / "file")
    assert (tmp_path / "file").read_bytes() == DATA
    assert server.cuts == 0
    if not several:
        assert server.sent == len(DATA)


def test_a_stalled_connection_does_not_hold_up_the_end(server, tmp_path, monkeypatch):
    monkeypatch.setattr(downloads, "STALLED_SECONDS", 0.3)
    server.pause = 0.02
    server.stalls = 1
    started = time.monotonic()
    download(server, tmp_path / "file")
    assert (tmp_path / "file").read_bytes() == DATA
    assert server.stalls == 0
    assert time.monotonic() - started < 3


def test_a_connection_that_fills_the_network_stays_alone(server, tmp_path):
    server.pause, server.shared = 0.04, True
    seen = []
    download(server, tmp_path / "file", lambda *_now: seen.append(server.open))
    assert (tmp_path / "file").read_bytes() == DATA
    # A second one had its chance, but the download was no faster with it.
    assert server.most_open == 2
    assert seen.count(1) > seen.count(2)


def test_the_last_connection_never_leaves(server, tmp_path):
    """One connection ended after it received data, and the network slowed down. Both
    were counted, so the only one left was told to go and the download never ended."""
    one = downloads._FileDownload(server.url, tmp_path / "file", 2)
    one._connections, one._busy = 1, {1, 2}
    assert one._adjust(0) == 0 and one._leaving == 1
    with open(tmp_path / "file", "w+b") as one._file:
        assert one._save(one._pieces[0], 0, b"data")
    assert one._connections == 1


def test_a_slower_network_keeps_half_of_the_connections(server, tmp_path):
    one = downloads._FileDownload(server.url, tmp_path / "file", 8)
    one._connections, one._busy, one._resumable = 6, {1, 2, 3, 4}, True
    assert one._adjust(100_000) == 0 and one._leaving == 2
    # The next measurement counts from the start, and at a good speed all may stay.
    one._busy = {1, 2, 3, 4}
    assert one._adjust(300_000) == 0 and one._leaving == 0


def test_two_connections_can_save_the_same_piece(server, tmp_path):
    one = downloads._FileDownload(server.url, tmp_path / "file", 8)
    piece = one._pieces[0]
    piece.end = 10
    with open(tmp_path / "file", "w+b") as one._file:
        assert one._save(piece, 0, b"01234")
        assert one._save(piece, 3, b"34567")
        assert one._save(piece, 0, b"012")
        assert not one._save(piece, 5, b"56789 and more")
    assert (tmp_path / "file").read_bytes() == b"0123456789"
    assert one.received == 10 and one._over.is_set()


def test_a_server_that_refuses_connections_is_left_alone(server, tmp_path):
    server.pause = 0.05
    server.most_allowed = 2
    download(server, tmp_path / "file")
    assert (tmp_path / "file").read_bytes() == DATA
    # Trying again after every measurement would add up to about 40.
    assert 0 < server.refused <= 8


def test_a_server_without_ranges_starts_over(server, tmp_path):
    server.ranges = False
    server.cut_after, server.cuts = 1_000_000, 1
    seen = []
    target = tmp_path / "file"
    download(server, target, lambda *now: seen.append(now))
    assert target.read_bytes() == DATA
    assert server.most_open == 1 and len(server.asked) == 2
    assert seen[-1] == (len(DATA), len(DATA))


def test_unusual_answers(server, tmp_path):
    target = tmp_path / "file"
    # The first answer ignores the range and is cut, the next one follows it.
    server.whole_first, server.cut_after, server.cuts = 1, 1_000_000, 1
    download(server, target)
    assert target.read_bytes() == DATA
    server.wrong_part = 1
    download(server, target)
    assert target.read_bytes() == DATA
    # Proxies that only pass on requests for the whole file, or no size.
    server.only_plain = server.unknown_size = True
    server.asked.clear()
    download(server, target)
    assert target.read_bytes() == DATA
    assert server.asked[-1] is None


def test_pieces_of_two_versions_are_never_mixed(server, tmp_path):
    server.pause = 0.01
    server.cut_after, server.cuts = 500_000, 1

    def progress(received, _size):
        if received and server.version == "1":
            server.data, server.version = DATA[::-1], "2"

    download(server, tmp_path / "file", progress)
    assert (tmp_path / "file").read_bytes() == DATA[::-1]


def test_the_checksum_comes_from_the_redirect(server, tmp_path):
    server.redirect_sha256 = "AB" * 32
    assert download(server, tmp_path / "file") == "ab" * 32
    server.redirect_sha256 = ""
    assert download(server, tmp_path / "file") is None


def test_what_stops_a_download(server, tmp_path):
    with pytest.raises(downloads.DiskError):
        downloads.download_file(server.url, tmp_path / "missing" / "file")
    server.pause = 0.02
    with pytest.raises(downloads.Cancelled):
        downloads.download_file(
            server.url, tmp_path / "file", is_cancelled=lambda: server.sent > 0
        )
    server.most_allowed = 0
    with pytest.raises(downloads.DownloadError, match="503"):
        download(server, tmp_path / "file")
    assert server.refused == 3


def _files(server, tmp_path, count):
    base = server.url.rpartition("/")[0]
    return [(f"{base}/{n}", tmp_path / f"{n % 3}" / f"{n}.png") for n in range(count)]


def test_small_files_are_counted_in_order(server, tmp_path):
    server.data, server.pause = b"sprite", 0.03
    files = _files(server, tmp_path, 40)
    counts = []

    def saved(count):
        counts.append(count)
        assert all(target.read_bytes() == b"sprite" for _, target in files[:count])

    downloads.download_files(files, saved)
    assert counts == sorted(set(counts)) and counts[-1] == 40
    assert 1 < server.most_open <= downloads.MAX_CONNECTIONS


def test_small_files_come_one_by_one_on_a_slow_network(server, tmp_path, monkeypatch):
    monkeypatch.setattr(downloads, "FILE_SECONDS", 0.0)
    server.data = b"sprite"
    downloads.download_files(_files(server, tmp_path, 10))
    assert server.most_open == 1 and len(server.asked) == 10


def test_a_large_file_gets_a_slow_network_for_itself(server, tmp_path, monkeypatch):
    monkeypatch.setattr(downloads, "FILE_SECONDS", 0.3)
    server.data, server.pause = b"sprite", 0.1
    files = _files(server, tmp_path, 14)
    most = []

    def saved(count):
        most.append(server.most_open)
        if count >= 10:
            server.data, server.pause = DATA[:300_000], 0.2
            server.most_open = server.open

    downloads.download_files(files, saved)
    # One more after each round of 1, 2 and 3 quick files. The server counts a
    # connection until its handler thread is done, which on a loaded computer can
    # outlast the client's finished file, so its high-water mark runs one over the
    # connections that were scheduled at once.
    assert max(most[:10]) <= 6
    assert server.most_open < 5


def test_small_files_stop_midway(server, tmp_path):
    server.pause = 0.1  # Every file takes five seconds.
    started = time.monotonic()
    with pytest.raises(downloads.Cancelled):
        downloads.download_files(
            _files(server, tmp_path, 3), is_cancelled=lambda: server.sent > 0
        )
    assert time.monotonic() - started < 2
    assert not list(tmp_path.rglob("*.png"))


def test_what_stops_small_files(server, tmp_path):
    files = _files(server, tmp_path, 10)
    server.data = b"sprite"
    with pytest.raises(downloads.Cancelled):
        downloads.download_files(files, is_cancelled=lambda: len(server.asked) > 2)
    assert len(server.asked) < 10
    server.most_allowed = 0
    with pytest.raises(downloads.DownloadError) as failed:
        downloads.download_files(files)
    assert failed.value.args[0] == files[0][1]
