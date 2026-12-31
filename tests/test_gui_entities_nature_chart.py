"""Qt characterization tests for the chart windows (gui_entities + charts).

The three chart windows moved from ``gui_entities.py`` to
``other_windows/charts/charts.py`` (which also builds the web Charts window);
everything else stayed. This file pins:

* ``NatureTableWidget`` — the nature-chart window backed by the real
  ``addon_files/nature_chart.html`` asset via ``resources.nature_chart_html_path``,
  now living in ``other_windows/charts/charts.py`` together with
  ``TableWidget`` (effectiveness) and ``IDTableWidget`` (generations) and the
  widget-free ``build_charts_data()`` behind the web Charts window.
* Lazy initialisation (``initialized``/``loaded`` flags, initUI-on-show) for
  ``License``/``Credits``/``Version_Dialog`` so eager singleton construction
  at startup stays cheap.
* ``Pokedex_Widget`` stays present in ``gui_entities``: exp deleted it, but
  main's ``singletons.py`` still constructs it.

These need real PyQt6 (a QApplication), so they run in the Qt / Tier-2 env; the
whole module skips cleanly where PyQt6 is absent OR has been mocked in
``sys.modules`` by another (Tier-1) test file. Run standalone with::

    pytest tests/test_gui_entities_nature_chart.py
"""

import importlib.util
import sys
import types
from pathlib import Path

import pytest

pytest.importorskip("PyQt6")  # Qt env only; skipped in the aqt-free Tier-1 env.


_SRC = Path(__file__).parent.parent / "src"


@pytest.fixture(autouse=True)
def _env_guard():
    """Skip gracefully when another test file has mocked PyQt6 in this run."""
    from PyQt6.QtWidgets import QDialog

    if not isinstance(QDialog, type):  # PyQt6 was mocked by another test
        pytest.skip(
            "real PyQt6 not active (mocked by another test); "
            "run tests/test_gui_entities_nature_chart.py standalone"
        )

    if str(_SRC) not in sys.path:
        sys.path.insert(0, str(_SRC))
    yield


def _stub_package(name):
    mod = types.ModuleType(name)
    mod.__path__ = [str(_SRC / name.replace(".", "/"))]
    mod.__package__ = name
    sys.modules[name] = mod
    return mod


def _load_real(name, relative_path):
    spec = importlib.util.spec_from_file_location(name, _SRC / relative_path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _stub_aqt(qdialog):
    """aqt stub: QDialog and Qt real (the widgets subclass/use them), the rest inert."""
    from PyQt6.QtCore import Qt, QTimer

    aqt_mod = types.ModuleType("aqt")
    aqt_mod.mw = None
    aqt_mod.QDialog = qdialog
    aqt_mod.QWebEnginePage = type("QWebEnginePage", (), {})
    aqt_mod.QWebEngineView = type("QWebEngineView", (), {})
    aqt_mod.gui_hooks = types.SimpleNamespace(theme_did_change=[])
    aqt_qt = types.ModuleType("aqt.qt")
    aqt_qt.QDialog = qdialog
    aqt_qt.qconnect = lambda signal, func: signal.connect(func)
    aqt_qt.Qt = Qt
    aqt_qt.QTimer = QTimer
    # Only used inside the (never built) web window; real ones are wired in
    # by the charts fixture below when the env has the WebEngine module.
    for name in ("QFrame", "QUrl", "QWebEngineProfile", "QWebEngineScript"):
        setattr(aqt_qt, name, None)
    aqt_mod.qt = aqt_qt
    aqt_theme = types.ModuleType("aqt.theme")
    aqt_theme.theme_manager = types.SimpleNamespace(night_mode=False)
    aqt_mod.theme = aqt_theme
    sys.modules["aqt"] = aqt_mod
    sys.modules["aqt.qt"] = aqt_qt
    sys.modules["aqt.theme"] = aqt_theme
    return aqt_mod


@pytest.fixture
def gui_entities(qapp):
    """Load ``gui_entities`` in isolation with aqt/utils/texts stubbed.

    ``Ankimon.resources`` is the REAL module so the windows read the real
    shipped HTML assets (license, credits).
    """
    saved = {
        name: sys.modules.get(name)
        for name in (
            "Ankimon",
            "Ankimon.pyobj",
            "Ankimon.pyobj.error_handler",
            "Ankimon.resources",
            "Ankimon.texts",
            "Ankimon.utils",
            "aqt",
            "aqt.qt",
            "aqt.utils",
            "markdown",
            "Ankimon.gui_entities",
        )
    }

    from PyQt6.QtWidgets import QDialog

    for pkg in ("Ankimon", "Ankimon.pyobj"):
        _stub_package(pkg)

    aqt_utils = types.ModuleType("aqt.utils")
    aqt_utils.showWarning = lambda *a, **k: None
    aqt_utils.showInfo = lambda *a, **k: None
    aqt_utils.tooltip = lambda *a, **k: None
    sys.modules["aqt.utils"] = aqt_utils
    _stub_aqt(QDialog)

    md = types.ModuleType("markdown")
    md.markdown = lambda text: f"<p>{text}</p>"
    sys.modules["markdown"] = md

    # Real resources module (aqt-free) so asset paths are the shipped ones.
    _load_real("Ankimon.resources", _SRC / "Ankimon" / "resources.py")

    texts = types.ModuleType("Ankimon.texts")
    texts.terms_text = "terms"
    texts.pokedex_html_template = "<!-- Table Rows Will Go Here -->"
    sys.modules["Ankimon.texts"] = texts

    ut = types.ModuleType("Ankimon.utils")

    def read_html_file(file_path):
        with open(file_path, "r", encoding="utf-8") as f:
            return f.read()

    def read_local_file(file_path):
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                return f.read()
        except FileNotFoundError:
            return None

    ut.read_html_file = read_html_file
    ut.read_local_file = read_local_file
    ut.read_github_file = lambda url: None
    ut.compare_files = lambda a, b: a == b
    ut.write_local_file = lambda path, content: None
    sys.modules["Ankimon.utils"] = ut

    eh = types.ModuleType("Ankimon.pyobj.error_handler")

    def _raise(parent=None, exception=None, message=""):
        raise AssertionError(f"show_warning_with_traceback called: {message}") from (
            exception
        )

    eh.show_warning_with_traceback = _raise
    sys.modules["Ankimon.pyobj.error_handler"] = eh

    module = _load_real("Ankimon.gui_entities", _SRC / "Ankimon" / "gui_entities.py")

    try:
        yield module
    finally:
        for name, val in saved.items():
            if val is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = val


@pytest.fixture
def charts(qapp):
    """Load ``other_windows.charts.charts`` in isolation with aqt stubbed.

    The real ``resources``/``services``/``gui_functions``/``web_theme`` load
    alongside it (all aqt-free), so the chart widgets read the real shipped
    HTML assets and ``build_charts_data`` reads the real ``eff_chart.json``.
    """
    saved = {
        name: sys.modules.get(name)
        for name in (
            "Ankimon",
            "Ankimon.other_windows",
            "Ankimon.other_windows.charts",
            "Ankimon.ankimon_items_web",
            "Ankimon.functions",
            "Ankimon.functions.gui_functions",
            "Ankimon.resources",
            "Ankimon.services",
            "Ankimon.ankimon_items_web.web_theme",
            "Ankimon.utils",
            "aqt",
            "aqt.qt",
            "aqt.theme",
            "Ankimon.other_windows.charts.charts",
        )
    }

    from PyQt6.QtCore import QUrl
    from PyQt6.QtWidgets import QDialog, QFrame

    try:
        from PyQt6.QtWebEngineCore import QWebEngineProfile, QWebEngineScript
    except ImportError:  # class bases only; the web window is never built here
        QWebEngineProfile = type("QWebEngineProfile", (), {})
        QWebEngineScript = type("QWebEngineScript", (), {})

    for pkg in (
        "Ankimon",
        "Ankimon.other_windows",
        "Ankimon.other_windows.charts",
        "Ankimon.ankimon_items_web",
        "Ankimon.functions",
    ):
        _stub_package(pkg)

    aqt_mod = _stub_aqt(QDialog)
    # The web classes are only class bases here; the tests never build the
    # web window itself (a QWebEngineView needs a booted WebEngine).
    aqt_mod.qt.QFrame = QFrame
    aqt_mod.qt.QUrl = QUrl
    aqt_mod.qt.QWebEngineProfile = QWebEngineProfile
    aqt_mod.qt.QWebEngineScript = QWebEngineScript

    ut = types.ModuleType("Ankimon.utils")

    def read_html_file(file_path):
        with open(file_path, "r", encoding="utf-8") as f:
            return f.read()

    ut.read_html_file = read_html_file
    sys.modules["Ankimon.utils"] = ut

    _load_real("Ankimon.resources", _SRC / "Ankimon" / "resources.py")
    _load_real("Ankimon.services", _SRC / "Ankimon" / "services.py")
    _load_real(
        "Ankimon.functions.gui_functions",
        _SRC / "Ankimon" / "functions" / "gui_functions.py",
    )
    _load_real(
        "Ankimon.ankimon_items_web.web_theme",
        _SRC / "Ankimon" / "ankimon_items_web" / "web_theme.py",
    )

    module = _load_real(
        "Ankimon.other_windows.charts.charts",
        _SRC / "Ankimon" / "other_windows" / "charts" / "charts.py",
    )

    try:
        yield module
    finally:
        for name, val in saved.items():
            if val is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = val


def _label_texts(widget):
    from PyQt6.QtWidgets import QLabel

    return [lbl.text() for lbl in widget.findChildren(QLabel)]


def test_nature_table_widget_is_lazy_and_renders_the_real_asset(charts):
    w = charts.NatureTableWidget()
    assert w.initialized is False
    assert w.layout() is None  # nothing built at construction time

    w.show_nature_chart()
    try:
        assert w.initialized is True
        assert w.windowTitle() == "Pokémon Nature Chart"
        texts = " ".join(_label_texts(w))
        # Real addon_files/nature_chart.html content reached the label.
        assert "Adamant" in texts
        assert "Boosted Stat (+10%)" in texts
    finally:
        w.close()

    # Second show must not rebuild the UI (single scroll area child).
    from PyQt6.QtWidgets import QScrollArea

    w.show_nature_chart()
    try:
        assert len(w.findChildren(QScrollArea)) == 1
    finally:
        w.close()


def test_eff_and_gen_chart_widgets_init_lazily(charts):
    eff = charts.TableWidget()
    gen = charts.IDTableWidget()
    assert eff.initialized is False
    assert gen.initialized is False

    eff.show_eff_chart()
    gen.show_gen_chart()
    try:
        assert eff.initialized is True
        assert eff.windowTitle() == "Pokémon Type Effectiveness Table"
        assert gen.initialized is True
        assert gen.windowTitle() == "Pokémon - Generations and ID"
    finally:
        eff.close()
        gen.close()


def test_build_charts_data_has_the_three_charts(charts):
    data = charts.build_charts_data()

    types = data["matchups"]["types"]
    assert len(types) == 18
    assert set(types) == {
        "Normal", "Fighting", "Flying", "Poison", "Ground", "Rock", "Bug",
        "Ghost", "Steel", "Fire", "Water", "Grass", "Electric", "Psychic",
        "Ice", "Dragon", "Dark", "Fairy",
    }
    # One row per attacking type, one multiplier per defending type.
    assert len(data["matchups"]["rows"]) == 18
    assert all(len(row) == 18 for row in data["matchups"]["rows"])
    # Spot checks from the shipped chart: Ground cannot hit Flying; Water is
    # halved by Grass; Fairy resists Dark. (Attack row, defend column.)
    assert data["matchups"]["rows"][types.index("Ground")][types.index("Flying")] == 0
    assert data["matchups"]["rows"][types.index("Water")][types.index("Grass")] == 0.5
    assert data["matchups"]["rows"][types.index("Dark")][types.index("Fairy")] == 0.5

    names = [nature["name"] for nature in data["natures"]]
    assert len(names) == 25
    neutral = [n for n in data["natures"] if n["raised"] is None]
    assert len(neutral) == 5
    assert "Adamant" in names

    assert len(data["generations"]) == 9
    assert data["generations"][0]["entries"][0]["total"] == 151
    assert data["generations"][-1]["entries"][0]["total"] == 1025


def test_build_charts_data_loses_only_the_matchups_to_a_bad_file(
    charts, monkeypatch, tmp_path
):
    """A matchups file that cannot be read keeps the other two charts whole.

    The natures and the generations have no file behind them, so a corrupt or
    missing ``eff_chart.json`` must leave them renderable; the page tells the
    player the grid is unavailable instead of failing every push.
    """
    monkeypatch.setattr(
        charts, "effectiveness_chart_file_path", tmp_path / "missing.json"
    )
    data = charts.build_charts_data()

    assert data["matchups"] is None
    assert len(data["natures"]) == 25
    assert len(data["generations"]) == 9

    # A corrupt file (not JSON) is survived the same way.
    corrupt = tmp_path / "corrupt.json"
    corrupt.write_text("{not json", encoding="utf-8")
    monkeypatch.setattr(charts, "effectiveness_chart_file_path", corrupt)
    data = charts.build_charts_data()

    assert data["matchups"] is None
    assert len(data["natures"]) == 25
    assert len(data["generations"]) == 9


def test_license_and_credits_init_lazily(gui_entities):
    lic = gui_entities.License()
    cred = gui_entities.Credits()
    assert lic.initialized is False
    assert cred.initialized is False

    lic.show_window()
    cred.show_window()
    try:
        assert lic.initialized is True
        assert cred.initialized is True
    finally:
        lic.close()
        cred.close()


def test_version_dialog_defers_reading_updateinfos(gui_entities):
    dlg = gui_entities.Version_Dialog()
    # Construction must not read/convert updateinfos.md (the file is only
    # written at runtime by changelog.py; eager markdown(None) used to crash).
    assert dlg.loaded is False
    assert dlg.text_browser.toPlainText() == ""
    assert not hasattr(dlg, "local_content")


def test_pokedex_widget_still_exists_for_singletons(gui_entities):
    # exp deleted Pokedex_Widget, but main's singletons.py still constructs it;
    # F43 keeps it (removal belongs to the Ankidex row).
    assert hasattr(gui_entities, "Pokedex_Widget")
