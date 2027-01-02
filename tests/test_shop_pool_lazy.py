"""The daily-shop item pool must not be built while importing its module.

``utils.daily_item_list()`` scans the sprites directory and, when it is absent,
opens the sprite-download agreement dialog. ``ankimon_shop`` used to call it at
module scope (``DAILY_ITEMS_POOL = daily_item_list()``), which made two things
true that should not have been:

* ``singletons`` imports ``ankimon_shop``, and ``battle_loop.on_review_card``
  lazily imports ``singletons`` — so on a profile whose sprites had not been
  downloaded, the first card review could surface a modal download dialog from
  inside a stats notification.
* Building a ``QWidget`` before a ``QApplication`` exists makes Qt call
  ``abort()``. That is a process death, not an exception, so the ``try/except
  Exception`` around that lazy import could not contain it: the Tier-1 harness
  gate died with SIGABRT on any machine where PyQt6 was importable.

These tests pin the lazy accessor and the no-QApplication guard.
"""

import importlib
import sys
import types

import pytest

from conftest import isolated_modules


@pytest.fixture
def download_sprites():
    """Import ``download_sprites`` with a genuine PyQt6 underneath it.

    Earlier modules in the suite replace ``PyQt6`` with a ``MagicMock``, which
    turns ``from PyQt6.QtWidgets import QTextEdit`` (via ``gui_entities``) into
    an ImportError. ``isolated_modules`` drops those entries for the duration so
    the real package — a documented test dependency — loads, and restores
    ``sys.modules`` EXACTLY afterwards: the submodules imported inside the block
    and the synthetic ``aqt`` modules installed below are removed again, so a
    later test that installs a mocked ``PyQt6`` parent cannot end up with
    genuine children hanging off it.
    """
    with isolated_modules(
        "PyQt6",
        "aqt",
        extra=("Ankimon.pyobj.download_sprites", "Ankimon.gui_entities"),
    ):
        # `gui_entities` (imported transitively) wants `aqt.qt.QDialog/qconnect`
        # and `aqt.utils`; Anki is absent from CI, so forward to the real PyQt6
        # the way Anki's own `aqt.qt` does.
        import PyQt6.QtCore
        import PyQt6.QtGui
        import PyQt6.QtWidgets

        aqt = types.ModuleType("aqt")
        aqt.__path__ = []
        aqt.mw = None
        aqt_qt = types.ModuleType("aqt.qt")
        for source in (PyQt6.QtCore, PyQt6.QtGui, PyQt6.QtWidgets):
            for name in dir(source):
                if not name.startswith("_"):
                    setattr(aqt_qt, name, getattr(source, name))
        aqt_qt.qconnect = lambda signal, slot: signal.connect(slot)
        aqt_utils = types.ModuleType("aqt.utils")
        aqt_utils.showWarning = lambda *a, **k: None
        aqt_utils.showInfo = lambda *a, **k: None
        aqt_utils.tooltip = lambda *a, **k: None
        sys.modules["aqt"] = aqt
        sys.modules["aqt.qt"] = aqt_qt
        sys.modules["aqt.utils"] = aqt_utils

        try:
            module = importlib.import_module("Ankimon.pyobj.download_sprites")
        except Exception as e:
            # Deliberately NOT pytest.skip. PyQt6 is a documented test
            # dependency and `aqt` is supplied right here, so an import failure
            # means the stub set has drifted from what the module imports — and
            # a skip would report that as green with every test in this file
            # silently disabled, which is this file's own subject matter.
            raise AssertionError(
                "download_sprites is no longer importable with this fixture's "
                "Qt stubs — extend them to cover its new imports rather than "
                f"letting these tests silently skip. Original error: {e!r}"
            ) from e
        yield module


def _fresh_import(monkeypatch, calls):
    """Import ``ankimon_shop`` fresh with ``daily_item_list`` recording calls."""
    utils = importlib.import_module("Ankimon.utils")
    monkeypatch.setattr(
        utils,
        "daily_item_list",
        lambda: calls.append(1) or [{"name": "potion", "price": 10}],
    )
    sys.modules.pop("Ankimon.pyobj.ankimon_shop", None)
    return importlib.import_module("Ankimon.pyobj.ankimon_shop")


def test_importing_ankimon_shop_does_not_build_the_pool(monkeypatch):
    calls = []
    _fresh_import(monkeypatch, calls)
    assert calls == [], "importing ankimon_shop scanned the sprites directory"


def test_pool_is_built_on_first_use_and_memoized(monkeypatch):
    calls = []
    shop = _fresh_import(monkeypatch, calls)

    assert shop.get_daily_items_pool() == [{"name": "potion", "price": 10}]
    assert calls == [1]
    # Second call must reuse the cached pool, not re-scan.
    assert shop.get_daily_items_pool() == [{"name": "potion", "price": 10}]
    assert calls == [1]


def test_pool_degrades_to_a_list_when_the_scan_returns_nothing(monkeypatch):
    # daily_item_list() returns None on some failure paths; len()/random.sample()
    # in the callers must still get a sequence.
    utils = importlib.import_module("Ankimon.utils")
    monkeypatch.setattr(utils, "daily_item_list", lambda: None)
    sys.modules.pop("Ankimon.pyobj.ankimon_shop", None)
    shop = importlib.import_module("Ankimon.pyobj.ankimon_shop")

    assert shop.get_daily_items_pool() == []


def test_download_dialog_is_skipped_without_a_qapplication(
    monkeypatch, download_sprites
):
    """The guard has to be a check, not a try/except — Qt aborts the process."""

    def _explode(*args, **kwargs):
        raise AssertionError("built a QWidget with no QApplication")

    monkeypatch.setattr(download_sprites, "AgreementDialog", _explode)
    monkeypatch.setattr(
        download_sprites.QApplication, "instance", staticmethod(lambda: None)
    )

    assert download_sprites.show_agreement_and_download_dialog() is None


def test_download_dialog_still_runs_when_a_qapplication_exists(
    monkeypatch, download_sprites
):
    built = []

    class _Dialog:
        def exec(self):
            built.append(1)
            return object()  # never equals QDialog.DialogCode.Accepted

    # A stand-in that satisfies the guard's isinstance check: patch the class
    # the module looks up AND make instance() hand back one of it.
    class _App:
        @staticmethod
        def instance():
            return _app

    _app = _App()

    monkeypatch.setattr(download_sprites, "AgreementDialog", _Dialog)
    monkeypatch.setattr(download_sprites, "QApplication", _App)

    download_sprites.show_agreement_and_download_dialog()
    assert built == [1], "the guard swallowed a legitimate GUI-mode call"


@pytest.mark.parametrize(
    ("agreed", "succeeded", "expected"),
    [
        (False, False, False),
        (True, False, False),
        (True, True, True),
    ],
)
def test_download_dialog_reports_completion_status(
    monkeypatch, download_sprites, agreed, succeeded, expected
):
    class _Agreement:
        def exec(self):
            return (
                download_sprites.QDialog.DialogCode.Accepted
                if agreed
                else download_sprites.QDialog.DialogCode.Rejected
            )

    class _Download:
        def __init__(self, force_download=False):
            self.force_download = force_download
            self.download_succeeded = False

        def setAttribute(self, _attr):
            pass

        def exec(self):
            self.download_succeeded = succeeded

    class _App:
        @staticmethod
        def instance():
            return _app

    _app = _App()

    monkeypatch.setattr(download_sprites, "AgreementDialog", _Agreement)
    monkeypatch.setattr(download_sprites, "DownloadDialog", _Download)
    monkeypatch.setattr(download_sprites, "QApplication", _App)

    assert download_sprites.show_agreement_and_download_dialog(True) is expected


@pytest.mark.parametrize("success", [False, True])
def test_on_download_finished_records_completion_flag(
    monkeypatch, download_sprites, success
):
    from unittest import mock

    monkeypatch.setattr(download_sprites, "QMessageBox", mock.Mock())
    monkeypatch.setattr(
        importlib.import_module("Ankimon.functions.sprite_functions"),
        "_clear_sprite_cache",
        lambda: None,
    )
    monkeypatch.setattr(
        importlib.import_module("Ankimon.utils"), "clear_utils_caches", lambda: None
    )
    if success:
        monkeypatch.setattr(
            importlib.import_module("Ankimon.functions.item_wishlist"),
            "on_sprites_installed",
            lambda: None,
        )
    dialog = types.SimpleNamespace(
        download_succeeded=not success,
        status_label=mock.Mock(),
        cancel_button=mock.Mock(),
        start_button=mock.Mock(),
        progress_bar=mock.Mock(),
    )

    download_sprites.DownloadDialog.on_download_finished(dialog, success, "done")
    assert dialog.download_succeeded is success


def test_download_thread_fails_and_cleans_partial_file_on_extract_oserror(
    monkeypatch, download_sprites, tmp_path
):
    import zipfile

    dest = tmp_path / "sprites"
    dest.mkdir()
    thread = download_sprites.DownloadThread(["https://example.invalid/sprites.zip"], dest)
    finished = []
    thread.download_finished_signal.connect(
        lambda ok, msg: finished.append((ok, msg))
    )

    def fake_download():
        with zipfile.ZipFile(thread._temp_zip_path, "w") as archive:
            archive.writestr("a.png", b"good")
            archive.writestr("b.png", b"partial-data")
        return True

    original_extract = zipfile.ZipFile.extract

    def flaky_extract(self, member, path=None, pwd=None):
        name = member.filename if isinstance(member, zipfile.ZipInfo) else member
        if name == "b.png":
            (dest / name).write_bytes(b"part")
            raise OSError("disk full")
        return original_extract(self, member, path, pwd)

    monkeypatch.setattr(thread, "_download", fake_download)
    monkeypatch.setattr(zipfile.ZipFile, "extract", flaky_extract)

    thread.run()

    assert finished == [(False, "Error during file extraction.")]
    assert not (dest / "b.png").exists()
    assert not thread._flag_file_path.exists()
    assert not thread._final_zip_path.exists()
    assert not thread._temp_zip_path.exists()
