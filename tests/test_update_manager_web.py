import importlib.util
import io
import json
import re
import sys
import types
import urllib.error
from email.message import Message
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse

import pytest


ROOT = Path(__file__).resolve().parents[1]
ADDON = ROOT / "src" / "Ankimon"
UPDATE_PAGE = ADDON / "ankimon_manager_web" / "update_manager"

WEB_PAGES = (
    "ankimon_items_web/shop.html",
    "ankimon_items_web/settings.html",
    "ankidex/ankidex.html",
    "ankimon_profile_web/profile.html",
    "ankimon_profile_web/team.html",
    "ankimon_pc_web/pc.html",
    "ankimon_mobile_web/mobile.html",
    "ankimon_mobile_web/history.html",
    "ankimon_manager_web/backup_manager/backup_manager.html",
)


class PageLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.local_resources = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        resource = (
            attrs.get("src")
            if tag == "script"
            else attrs.get("href")
            if tag == "link"
            else None
        )
        if (
            resource
            and not urlparse(resource).scheme
            and not resource.startswith("qrc:")
        ):
            self.local_resources.append(resource.split("?", 1)[0])


def test_web_ui_pages_keep_assets_resolvable():
    pages = (
        *WEB_PAGES,
        "ankimon_manager_web/update_manager/update_manager.html",
    )
    for relative_path in pages:
        page = ADDON / relative_path
        parser = PageLinks()
        parser.feed(page.read_text(encoding="utf-8"))

        assert all((page.parent / item).exists() for item in parser.local_resources)


def _page():
    return [
        (UPDATE_PAGE / f"update_manager.{kind}").read_text(encoding="utf-8")
        for kind in ("html", "css", "js")
    ]


def _bridge_source():
    return (ADDON / "pyobj" / "update_manager_web.py").read_text(encoding="utf-8")


def test_page_and_bridge_agree():
    """A renamed callback, slot or element fails silently in the web view."""
    html, _css, javascript = _page()
    bridge_source = _bridge_source()
    sent = set(re.findall(r'_send(?:_from_worker)?\(\s*"(on\w+)"', bridge_source))
    handled = set(re.findall(r"window\.(on\w+) =", javascript))
    assert sent and sent == handled
    called = set(re.findall(r"\bbridge\.(\w+)\(", javascript))
    slots = set(re.findall(r"@pyqtSlot\([^\n]*\)\n    def (\w+)\(", bridge_source))
    assert called and called <= slots
    ids = {"nav-menu"}  # nav-switcher.js adds the title menu.
    ids |= set(re.findall(r'\bid="([\w-]+)"', html))
    used = set(
        re.findall(
            r"\b(?:byId|setText|setFacts|setDay|setSwitch)\('([\w-]+)'", javascript
        )
    )
    assert used and used <= ids
    revisions = re.findall(r'update_manager\.(?:js|css)\?v=([\d.]+)"', html)
    assert len(revisions) == 2 and revisions[0] == revisions[1]


def test_page_shows_every_section_and_channel():
    html, _css, _javascript = _page()
    assert re.findall(r'data-tab="(\w+)"', html) == ["releases", "sprites", "developer"]
    # From safest to riskiest, each with its own sprite.
    tabs = re.findall(
        r'data-release-view="([\w-]+)" title="[^"]+"><img src="[^"]*/([\w-]+)\.png"',
        html,
    )
    assert [view for view, _icon in tabs] == ["stable", "experimental", "pre-release"]
    assert len({icon for _view, icon in tabs}) == 3
    assert re.findall(r'data-developer-view="(\w+)"', html) == ["source", "current"]
    dialogue = html[html.index('id="update-dialogue"') : html.index("dialogue-actions")]
    assert 'role="status"' in dialogue and 'class="px-progress"' in dialogue
    assert 'role="dialog" aria-modal="true" aria-labelledby="modal-title"' in html


def test_only_the_notification_control_changes_the_channel():
    javascript = _page()[2]
    assert javascript.count("bridge.setChannel(") == 1
    # The definition, a choice made while another was being saved, and the
    # control itself. Nothing else.
    calls = re.findall(r"[^\n]*\bsaveChannel\b[^\n]*", javascript)
    assert [call.strip() for call in calls] == [
        "function saveChannel() {",
        "if (saved && channelSelect.value !== target) return saveChannel();",
        "wireStepper(channelSelect, saveChannel);",
    ], "browsing a tab must not follow it"


def test_token_never_leaves_its_field():
    html, _css, javascript = _page()
    field = re.search(r'<input id="github-token"[^>]*>', html)[0]
    assert 'type="password"' in field and 'autocomplete="off"' in field
    uses = re.findall(
        r"[^\n]*(?:tokenInput|byId\('github-token'\))\.value[^\n]*", javascript
    )
    assert sorted(use.strip() for use in uses) == [
        "bridge.setGitHubToken(tokenInput.value);",
        "byId('github-token-save').disabled = busy || !tokenInput.value.trim();",
        "const entering = Boolean(tokenInput.value);",
        "if (!bridge || !tokenInput.value.trim()) return;",
        "tokenInput.value = '';",
    ]


def test_every_install_is_confirmed():
    """The one call that installs runs from the pop-up's confirm button, or for
    "Update Now" in the pop-up that Ankimon opens by itself."""
    javascript = _page()[2]
    assert javascript.count("bridge.installUpdate(") == 1
    assert javascript.count("startInstall(") == 3
    install = javascript[javascript.index("\tfunction install(") :]
    install = install[: install.index("\n\t}\n")]
    assert "() => startInstall(sourceType, sourceName, `${" in install
    assert "{ requireTrust }," in install
    assert "confirm.disabled = !armed || !checkbox.checked;" in javascript
    outside = javascript[javascript.index("\tfunction installPrompted(") :]
    outside = outside[: outside.index("\n\t}\n")]
    # A Git checkout is never changed without the page's own question.
    assert outside.index("updateData.git_clone) return;") < outside.index(
        "startInstall("
    )
    assert re.findall(r"[^\n]*\binstallPrompted\b[^\n]*", javascript) == [
        "\t\tif (bridge && updateData && !busyOperations.size)"
        " bridge.takePrompted(installPrompted);",
        "\tfunction installPrompted(prompted) {",
    ], "only Python can ask for an install"


def test_progress_text_is_plain():
    """Python words what the dialogue box shows while an update runs."""
    pyobj = ADDON / "pyobj"
    updater_source = (pyobj / "update_manager.py").read_text(encoding="utf-8")
    assert 'send_progress(100, 100, "Update complete.")' in updater_source
    assert '"Update complete!"' not in updater_source
    sprite_source = (pyobj / "sprite_updater.py").read_text(encoding="utf-8")
    assert 'f"Successfully updated {total_files} sprites."' in sprite_source
    bridge_source = _bridge_source()
    # Players know main as "the pre-release"; a Git checkout keeps its name.
    assert 'if source_name == "main" and not self._git_clone:' in bridge_source
    assert '"the latest pre-release"' in bridge_source
    assert 'else "the pre-release"' in bridge_source


def test_shell_routes_update_manager_from_help_menu():
    shell = (ADDON / "ankimon_items_web" / "shop_obj.py").read_text(encoding="utf-8")
    menu = (ADDON / "menu_buttons.py").read_text(encoding="utf-8")

    assert 'SCREEN_UPDATE = "update_manager"' in shell
    assert "def openUpdateManager(self)" in shell
    assert "update_manager" in shell
    assert '_open_shell_at("update_manager")' in menu
    assert "from .pyobj.update_dialog import UpdateDialog" not in menu


# --- the bridge at runtime ------------------------------------------------------
#
# Loaded from source with aqt, PyQt6 and the service registry stubbed, the way
# tests/test_update_manager.py loads the updater: sibling tests replace
# sys.modules['Ankimon'] and friends at import time, so every key touched is
# snapshotted and restored, and nothing leaks into them.


def _load_update_manager_bridge():
    keys = (
        "aqt",
        "aqt.operations",
        "PyQt6",
        "PyQt6.QtCore",
        "PyQt6.QtGui",
        "Ankimon",
        "Ankimon.pyobj",
        "Ankimon.resources",
        "Ankimon.services",
        "Ankimon.pyobj.update_manager",
        "Ankimon.pyobj.update_manager_web",
    )
    saved = {key: sys.modules.get(key) for key in keys}
    try:
        aqt = types.ModuleType("aqt")
        aqt.mw = None
        operations = types.ModuleType("aqt.operations")
        operations.QueryOp = object
        qt_core = types.ModuleType("PyQt6.QtCore")
        qt_core.QObject = object
        qt_core.QUrl = object
        qt_core.QTimer = object
        qt_core.Qt = types.SimpleNamespace()
        qt_core.pyqtSlot = lambda *_args, **_kwargs: lambda function: function
        qt_gui = types.ModuleType("PyQt6.QtGui")
        qt_gui.QDesktopServices = object
        registry = types.ModuleType("Ankimon.services")
        registry.services = types.SimpleNamespace(db=None, logger=None)
        sys.modules.update(
            {
                "aqt": aqt,
                "aqt.operations": operations,
                "PyQt6": types.ModuleType("PyQt6"),
                "PyQt6.QtCore": qt_core,
                "PyQt6.QtGui": qt_gui,
                "Ankimon.services": registry,
            }
        )
        for name, path in (("Ankimon", ADDON), ("Ankimon.pyobj", ADDON / "pyobj")):
            package = types.ModuleType(name)
            package.__path__ = [str(path)]
            sys.modules[name] = package
        for name, relative in (
            ("Ankimon.resources", "resources.py"),
            ("Ankimon.pyobj.update_manager", "pyobj/update_manager.py"),
            ("Ankimon.pyobj.update_manager_web", "pyobj/update_manager_web.py"),
        ):
            spec = importlib.util.spec_from_file_location(name, ADDON / relative)
            module = importlib.util.module_from_spec(spec)
            sys.modules[name] = module
            spec.loader.exec_module(module)
        return sys.modules["Ankimon.pyobj.update_manager_web"]
    finally:
        for key, module in saved.items():
            if module is None:
                sys.modules.pop(key, None)
            else:
                sys.modules[key] = module


web = _load_update_manager_bridge()
updater = web.updater


class _QueryOp:
    """Anki's QueryOp, run to completion as soon as it is started."""

    def __init__(self, parent, op, success):
        self.op = op
        self.success = success
        self.on_failure = None

    def failure(self, callback):
        self.on_failure = callback
        return self

    def without_collection(self):
        return self

    def run_in_background(self):
        try:
            result = self.op(None)
        except Exception as error:
            self.on_failure(error)
            return
        self.success(result)


class _HeldQueryOp(_QueryOp):
    """A QueryOp that waits in ``started`` until the test runs it."""

    started = []

    def run_in_background(self):
        self.started.append(self)

    def finish(self):
        _QueryOp.run_in_background(self)


def _pull(number, state="open", merged=False, merged_at=None, sha=None):
    return {
        "number": number,
        "title": f"Example pull request {number}",
        "state": state,
        "merged": merged,
        "merged_at": merged_at,
        "head": {"ref": f"feature/{number}", "sha": sha or f"{number:040x}"},
        "user": {"login": "someone"},
    }


def _github(monkeypatch, responses):
    """Answer the updater's API calls from ``responses`` (endpoint -> payload).

    An endpoint that is missing answers 404, the way GitHub does.
    """
    calls = []

    def api_get(endpoint):
        calls.append(endpoint)
        updater._api_request_state.error = None
        if endpoint not in responses:
            updater._api_request_state.error = "not_found"
            return None
        return responses[endpoint]

    monkeypatch.setattr(updater, "_api_get", api_get)
    return calls


@pytest.fixture
def bridge(monkeypatch):
    monkeypatch.setattr(web, "QueryOp", _QueryOp)
    page = types.SimpleNamespace(runJavaScript=lambda script: None)
    view = types.SimpleNamespace(page=lambda: page, isVisible=lambda: True)
    window = types.SimpleNamespace(
        webview_update=view, close=lambda: None, isMinimized=lambda: False
    )
    instance = web.UpdateManagerBridge(window)
    instance.sent = []
    instance._send = lambda callback, payload: instance.sent.append((callback, payload))
    return instance


def test_release_options_separate_channels_and_use_version_order(monkeypatch):
    def unexpected_fetch():
        pytest.fail("Rendering the release list must not contact GitHub again")

    monkeypatch.setattr(updater, "fetch_releases", unexpected_fetch)
    releases = [
        {"name": "2.31-E", "body": "Not needed by the UI"},
        {"name": "2.03", "published_at": "2026-06-10T00:00:00Z"},
        {"name": "2.5.2-E"},
        {"name": "2.4.0"},
    ]
    options = web._release_options(releases, "2.4.0")
    assert [(o["name"], o["channel"], o["latest"], o["older"]) for o in options] == [
        ("2.31-E", "experimental", False, True),
        ("2.03", "stable", False, True),
        ("2.5.2-E", "experimental", True, False),
        ("2.4.0", "stable", True, False),
    ]
    assert options[1]["published_at"] == releases[1]["published_at"]
    assert "body" not in options[0]
    assert web._release_options([], "2.5.2-E") == []
    assert web._release_options(releases[:1], "2.5.2-E")[0]["channel"] == "experimental"


def test_channel_switch_only_saves_valid_preferences(bridge, monkeypatch):
    saved = {}
    settings = types.SimpleNamespace(set=saved.__setitem__, get=saved.get)
    monkeypatch.setattr(updater, "_get_settings", lambda: settings)
    monkeypatch.setattr(updater, "read_update_state", lambda: None)
    assert updater.get_update_channel(installed_version="2.5.2-E") == "experimental"
    assert updater.get_update_channel(installed_version="2.03") == "stable"
    assert bridge.setChannel("stable")
    assert updater.get_update_channel(installed_version="2.5.2-E") == "stable"
    assert updater.get_update_channel() == "stable"
    assert not bridge.setChannel("not-a-channel")
    assert saved == {"misc.update_channel": "stable"}
    assert bridge.setChannel("experimental")
    assert updater.get_update_channel() == "experimental"

    def fail_to_write(*_args):
        raise OSError("read only")

    settings.set = fail_to_write
    assert not bridge.setChannel("stable")
    assert updater.get_update_channel() == "experimental"
    monkeypatch.setattr(updater, "_get_settings", lambda: None)
    assert not bridge.setChannel("stable")


def _lookup_replies(bridge):
    return [
        payload
        for callback, payload in bridge.sent
        if callback == "onPullRequestLookup"
    ]


def test_lookup_adds_an_open_pull_request_the_install_path_accepts(bridge, monkeypatch):
    _github(
        monkeypatch,
        {
            "pulls?state=open&per_page=100": [_pull(2000)],
            "pulls/2000": _pull(2000),
        },
    )
    # What the same pull request looks like when the open list loads it.
    listed_entry = updater.fetch_open_prs()[0]
    bridge._prs = [
        {"number": 1055, "title": "Loaded", "head_ref": "a", "head_sha": "b"}
    ]

    assert bridge.lookupPullRequest("#2000") == {"pending": True}

    assert _lookup_replies(bridge) == [
        {"number": 2000, "status": "open", "pr": listed_entry},
    ]
    # Same keys and values as a listed pull request: nothing downstream can
    # tell a looked-up entry from a loaded one.
    assert [entry["number"] for entry in bridge._prs] == [1055, 2000]
    assert bridge._prs[1] == listed_entry
    source = bridge._resolve_source("pr", "2000")
    assert source["entry"] == listed_entry
    assert source["label"] == "PR #2000 (Example pull request 2000)"
    assert bridge._resolve_source("pr", "1055")["entry"]["number"] == 1055
    with pytest.raises(ValueError):
        bridge._resolve_source("pr", "9999")
    # A lookup is not an operation the install buttons wait for.
    assert not [
        callback for callback, _ in bridge.sent if callback == "onUpdateOperation"
    ]


@pytest.mark.parametrize(
    ("pull", "status"),
    (
        (_pull(2002, state="closed"), "closed"),
        (
            _pull(2001, state="closed", merged=True, merged_at="2026-11-01T10:00:00Z"),
            "merged",
        ),
        # The merged flag is not always in the payload; merged_at says it too.
        (
            {
                **_pull(2003, state="closed", merged_at="2026-11-01T10:00:00Z"),
                "merged": None,
            },
            "merged",
        ),
    ),
)
def test_lookup_reports_a_closed_or_merged_pull_request(
    bridge, monkeypatch, pull, status
):
    number = pull["number"]
    _github(monkeypatch, {f"pulls/{number}": pull})

    bridge.lookupPullRequest(str(number))

    assert _lookup_replies(bridge) == [{"number": number, "status": status}]
    assert bridge._prs == [] and bridge._looked_up_prs == {}
    with pytest.raises(ValueError):
        bridge._resolve_source("pr", str(number))


def _http_error(code, body, remaining=None):
    headers = Message()
    if remaining is not None:
        headers["X-RateLimit-Remaining"] = remaining
    return urllib.error.HTTPError(
        "https://api.github.com/repos/h0tp-ftw/ankimon/pulls/2000",
        code,
        "error",
        headers,
        io.BytesIO(body),
    )


@pytest.mark.parametrize(
    ("error", "status"),
    (
        (_http_error(404, b'{"message":"Not Found"}'), "not_found"),
        (
            _http_error(403, b'{"message":"API rate limit exceeded"}', remaining="0"),
            "rate_limited",
        ),
        (_http_error(429, b"{}"), "rate_limited"),
        (urllib.error.URLError("offline"), "connection"),
        (_http_error(502, b"{}"), "api_error"),
    ),
)
def test_lookup_maps_github_errors_like_the_rest_of_the_updater(
    bridge, monkeypatch, error, status
):
    # Through the real _api_get, so the mapping is the one every other
    # request uses.
    def urlopen(*_args, **_kwargs):
        raise error

    monkeypatch.setattr(updater.urllib.request, "urlopen", urlopen)

    bridge.lookupPullRequest("2000")

    assert _lookup_replies(bridge) == [{"number": 2000, "status": status}]
    assert bridge._prs == []
    # The worker consumed the error itself (it is per thread); none is left.
    assert updater.consume_api_error() is None


@pytest.mark.parametrize(
    "text",
    (
        "",
        " ",
        "0",
        "#0",
        "00",
        "abc",
        "-5",
        "12a",
        "1e3",
        "##12",
        "1 2",
        "1234567890123",
    ),
)
def test_lookup_refuses_anything_but_a_positive_pull_request_number(
    bridge, monkeypatch, text
):
    calls = _github(monkeypatch, {})

    assert bridge.lookupPullRequest(text) == {
        "success": False,
        "message": "Enter a pull request number.",
    }
    assert calls == []
    assert _lookup_replies(bridge) == [{"number": text, "status": "invalid"}]
    assert bridge._prs == []


def test_lookup_keeps_one_entry_per_number(bridge, monkeypatch):
    responses = {"pulls/2000": _pull(2000), "pulls/1055": _pull(1055, sha="f" * 40)}
    _github(monkeypatch, responses)
    bridge._prs = [
        {"number": 1055, "title": "Loaded", "head_ref": "a", "head_sha": "old"}
    ]

    bridge.lookupPullRequest("2000")
    bridge.lookupPullRequest("02000")
    bridge.lookupPullRequest("1055")

    assert sorted(entry["number"] for entry in bridge._prs) == [1055, 2000]
    # Looking up a listed number refreshes its entry rather than adding one.
    assert bridge._resolve_source("pr", "1055")["entry"]["head_sha"] == "f" * 40
    assert sorted(bridge._looked_up_prs) == ["1055", "2000"]


def test_developer_reload_keeps_pull_requests_found_by_number(bridge, monkeypatch):
    responses = {
        "tags?per_page=100": [],
        "releases?per_page=100": [],
        "branches": [],
        "pulls?state=open&per_page=100": [_pull(1055)],
        "pulls/2000": _pull(2000, sha="1" * 40),
    }
    _github(monkeypatch, responses)
    bridge.lookupPullRequest("2000")

    bridge.loadDeveloperData()

    # The reload lists 1055 only, and 2000 (found by number, perhaps still
    # selected in the page) stays installable.
    assert sorted(entry["number"] for entry in bridge._prs) == [1055, 2000]
    assert bridge._resolve_source("pr", "2000")["entry"]["head_sha"] == "1" * 40
    developer = [
        payload for callback, payload in bridge.sent if callback == "onDeveloperData"
    ]
    assert [entry["number"] for entry in developer[-1]["prs"]] == [1055]

    # Once the loaded list has it too, its (fresher) entry is the only one.
    responses["pulls?state=open&per_page=100"] = [
        _pull(1055),
        _pull(2000, sha="2" * 40),
    ]
    bridge.loadDeveloperData()

    assert sorted(entry["number"] for entry in bridge._prs) == [1055, 2000]
    assert bridge._resolve_source("pr", "2000")["entry"]["head_sha"] == "2" * 40


def test_lookup_runs_off_the_ui_thread_once_per_number(bridge, monkeypatch):
    calls = _github(monkeypatch, {"pulls/2000": _pull(2000), "pulls/2001": _pull(2001)})
    monkeypatch.setattr(web, "QueryOp", _HeldQueryOp)
    monkeypatch.setattr(_HeldQueryOp, "started", [])

    assert bridge.lookupPullRequest("2000") == {"pending": True}
    assert bridge.lookupPullRequest("2000") == {"pending": True}
    assert bridge.lookupPullRequest("2001") == {"pending": True}

    # The slot returned before GitHub was asked anything; the same number
    # asked twice is one request, a second number is its own.
    assert calls == []
    assert len(_HeldQueryOp.started) == 2
    for operation in _HeldQueryOp.started:
        operation.finish()
    assert calls == ["pulls/2000", "pulls/2001"]
    assert [reply["number"] for reply in _lookup_replies(bridge)] == [2000, 2001]

    # Finished lookups can run again.
    bridge.lookupPullRequest("2000")
    assert len(_HeldQueryOp.started) == 3


def test_a_lookup_that_breaks_still_answers_the_page(bridge, monkeypatch):
    def broken(_number):
        raise RuntimeError("boom")

    monkeypatch.setattr(updater, "fetch_pull_request", broken)

    bridge.lookupPullRequest("2000")

    # The code error is reported, and the "Looking up" line still resolves.
    assert [callback for callback, _ in bridge.sent] == [
        "onUpdateCodeError",
        "onPullRequestLookup",
    ]
    assert _lookup_replies(bridge) == [{"number": 2000, "status": "api_error"}]


@pytest.fixture
def save(monkeypatch):
    """A save that starts empty. Values go through JSON, as in the database."""
    saved = {}
    database = types.SimpleNamespace(
        get_user_data=lambda key: json.loads(saved.get(key, "null")),
        set_user_data=lambda key, value: saved.update({key: json.dumps(value)}),
    )
    monkeypatch.setattr(web.services, "db", database)
    monkeypatch.setattr(updater, "read_update_state", lambda: None)
    return database


def _count_install(bridge):
    steps = bridge._read_pre_release_steps()
    bridge._save_pre_release_steps({**steps, "installs": steps["installs"] + 1})


def test_pre_release_steps_come_once_each_and_four_installs_apart(bridge, save):
    shown = {}
    for install in range(1, 21):
        name = bridge.getPreReleaseStep()
        if name:
            shown[install] = name
            assert bridge.finishPreReleaseStep(name)
        _count_install(bridge)
    # Before the first install, then after four and after eight of them.
    assert list(shown) == [1, 5, 9]
    assert sorted(shown.values()) == sorted(web._PRE_RELEASE_STEPS)


def test_pre_release_steps_come_in_a_random_order(bridge, save):
    first = {bridge.getPreReleaseStep() for _ in range(200)}
    assert first == set(web._PRE_RELEASE_STEPS)


def test_a_step_that_was_cancelled_or_failed_to_install_is_still_due(bridge, save):
    assert bridge.getPreReleaseStep() and bridge.getPreReleaseStep()
    assert bridge.finishPreReleaseStep("coat")
    assert not bridge.getPreReleaseStep(), "a second try goes straight to installing"
    assert not bridge.finishPreReleaseStep("coat")
    assert not bridge.finishPreReleaseStep("unknown")


def test_players_already_on_the_pre_release_meet_the_steps_later(
    bridge, save, monkeypatch
):
    monkeypatch.setattr(
        updater,
        "read_update_state",
        lambda: {"source_type": "branch", "source_name": "main"},
    )
    due = []
    for install in range(1, 21):
        name = bridge.getPreReleaseStep()
        if name:
            due.append(install)
            bridge.finishPreReleaseStep(name)
        _count_install(bridge)
    assert due == [5, 9, 13]


@pytest.mark.parametrize(
    "saved",
    [
        None,
        "button",
        [1, 2],
        {"installs": -3, "seen": "coat", "last": True},
        {"installs": "9", "seen": [None, {}, "gone"], "last": 4},
    ],
)
def test_damaged_step_data_counts_as_new(bridge, save, saved):
    save.set_user_data("pre_release_steps", saved)
    assert bridge._read_pre_release_steps() == {"installs": 0, "seen": [], "last": 0}
    assert bridge.getPreReleaseStep()


def test_a_save_that_cannot_be_read_never_blocks_an_install(bridge, save, monkeypatch):
    def broken(*_args):
        raise OSError("disk full")

    save.get_user_data = save.set_user_data = broken
    assert bridge.getPreReleaseStep()
    assert not bridge.finishPreReleaseStep("coat")
    assert not bridge.getDeveloperWarningHidden()
    assert not bridge.setDeveloperWarningHidden(True)
    monkeypatch.setattr(web.services, "db", None)
    assert not bridge.finishPreReleaseStep("coat")


@pytest.fixture
def installer(bridge, monkeypatch, tmp_path):
    """Installs without GitHub. ``works`` and ``sprites`` say how it goes."""
    from Ankimon.pyobj import sprite_updater

    run = types.SimpleNamespace(
        works=True, sprites=None, marks={}, refreshed=0, order=[]
    )
    entry = {"name": "2.6.0", "zipball_url": "zip", "published_at": None}
    bridge._releases, bridge.loadData = [entry], lambda: None
    for name, value in {
        "pause_sounds_for_update": lambda: None,
        "resume_sounds_after_update": lambda: run.order.append("sounds"),
        "stamp_addon_mod": lambda: run.order.append("date"),
        "fetch_branch_sha": lambda: "a" * 40,
        "fetch_source_sha": lambda: "a" * 40,
        "fetch_commit_date": lambda: None,
        "_download_branch_zip": lambda: "zip",
        "_download_zip_to_temp": lambda: "zip",
        "git_checkout_source": lambda: (run.works, ""),
    }.items():
        monkeypatch.setattr(updater, name, lambda *_args, _v=value, **_kw: _v())

    def apply_update(*_args, status_cb, **_kwargs):
        status_cb("__PROGRESS__100|100")
        return run.works, "", 1786186950

    def update_sprites(progress, status):
        run.order.append("sprites")
        status("Updating sprites (1/2)")
        for percent in (0, 50, 100):
            progress(percent)
        return run.sprites

    def refresh():
        run.refreshed += 1

    monkeypatch.setattr(updater, "apply_update", apply_update)
    monkeypatch.setattr(sprite_updater, "update_sprites_with_version", update_sprites)
    monkeypatch.setattr(sprite_updater, "refresh_sprites", refresh)
    monkeypatch.setattr(web, "user_path_sprites", str(tmp_path / "sprites"))
    monkeypatch.setattr(
        web.update_notice,
        "set_waiting",
        lambda kind, found: run.marks.update({kind: found}),
    )
    return run


@pytest.mark.parametrize(
    "source, git, works, counted",
    [
        (("branch", "main"), False, True, 1),
        (("branch", "main"), False, False, 0),
        (("branch", "main"), True, True, 0),
        (("release", "2.6.0"), False, True, 0),
    ],
)
def test_only_an_installed_pre_release_counts(
    bridge, save, installer, source, git, works, counted
):
    installer.works = works
    bridge._git_clone = git
    assert bridge.installUpdate(*source) == {"pending": True}
    assert dict(bridge.sent)["onUpdateFinished"]["success"] is works
    assert bridge._read_pre_release_steps()["installs"] == counted


@pytest.mark.parametrize("sprites", [True, None, False])
def test_new_sprites_come_with_any_version(bridge, save, installer, sprites):
    installer.sprites = sprites
    bridge._sprite_diff = found = {"new": True, "added": ["a.png"]}
    assert bridge.installUpdate("release", "2.6.0") == {"pending": True}
    # Anki may close during the sprites, so the version is finished before them.
    assert installer.order[:3] == ["sounds", "date", "sprites"]
    finished = dict(bridge.sent)["onUpdateFinished"]
    assert finished["success"] and finished["sprites"] is sprites
    percents = [
        data["percent"] for name, data in bridge.sent if name == "onUpdateProgress"
    ]
    assert percents == [90, 90, 95, 100]
    assert installer.refreshed == int(sprites is not None)
    # What did not download stays marked, and can be installed under Sprites.
    assert bridge._sprite_diff == (found if sprites is False else None)
    left = {} if sprites is False else {"sprites": None}
    assert installer.marks == {"version": False, **left}


def test_a_version_that_fails_brings_no_sprites(bridge, save, installer):
    installer.works, bridge._sprite_diff = False, {"added": ["a.png"]}
    bridge.installUpdate("release", "2.6.0")
    finished = dict(bridge.sent)["onUpdateFinished"]
    assert not finished["success"] and finished["sprites"] is None
    assert bridge._sprite_diff and installer.marks == {}


def test_pausing_hides_the_mark_and_not_the_sprites(bridge, installer):
    bridge._sprite_diff = found = {"new": True, "added": ["a.png"]}
    Path(web.user_path_sprites).mkdir()
    assert bridge.setSpriteSnooze(True) and installer.marks == {"sprites": None}
    assert bridge._sprite_state()["paused"] and bridge._sprite_diff is found
    assert bridge.setSpriteSnooze(False) and installer.marks == {"sprites": found}


@pytest.mark.parametrize("saved", [None, "", "[]", '{"snooze_until": "x"}', "{"])
def test_damaged_sprite_state_counts_as_never_updated(bridge, installer, saved):
    if saved is not None:
        path = Path(web.user_path_sprites).parent / "sprites_update_state.json"
        path.write_text(saved, encoding="utf-8")
    assert bridge._sprite_state() == {"paused": False, "updated_at": None}


def test_a_check_by_hand_marks_only_a_newer_set(bridge, installer, monkeypatch):
    from Ankimon.pyobj import sprite_updater

    found = {"status": "update_available", "new": True, "added": ["a.png"]}
    for result, mark in (
        (found, found),
        ({**found, "new": False}, None),
        (found, found),
        ({"status": "up_to_date"}, None),
    ):
        monkeypatch.setattr(
            sprite_updater, "calculate_sprite_diff", lambda *_a, _r=result, **_k: _r
        )
        bridge.checkSprites()
        assert installer.marks["sprites"] == mark
    bridge._sprite_diff = found
    bridge._mark_sprites()
    bridge._finish_sprite_update(None, {"success": True})
    assert installer.marks["sprites"] is None


def test_the_version_mark_follows_what_the_player_chooses(
    bridge, installer, monkeypatch
):
    state = {}
    monkeypatch.setattr(updater, "read_update_state", lambda: state)
    monkeypatch.setattr(updater, "is_git_clone", lambda: False)
    monkeypatch.setattr(
        updater, "set_update_skip_until", lambda until: state.update(skip_until=until)
    )
    channel = ["experimental"]
    monkeypatch.setattr(updater, "get_update_channel", lambda **_kwargs: channel[0])

    def set_channel(name):
        channel[0] = name
        return True

    monkeypatch.setattr(updater, "set_update_channel", set_channel)
    config = types.SimpleNamespace(config={})
    monkeypatch.setattr(web.services, "settings", config, raising=False)
    database = types.SimpleNamespace(get_config_value=lambda _key: channel[0])
    monkeypatch.setattr(web.services, "db", database)
    bridge._loaded = ("2.0", [{"name": "2.1"}, {"name": "1.9-E"}], None)
    assert bridge.setChannel("stable") and installer.marks["version"] is True
    assert bridge.setBranchSnooze(True) and installer.marks["version"] is False
    assert bridge.setBranchSnooze(False) and installer.marks["version"] is True
    assert bridge.setChannel("experimental") and installer.marks["version"] is False
    # A pause also works before the first load, or after one that failed.
    bridge._loaded = None
    installer.marks["version"] = True
    assert bridge.setBranchSnooze(True) and installer.marks["version"] is False


def test_loading_reports_what_waits(bridge, monkeypatch):
    marks, state = [], {"source_type": "branch", "source_name": "main"}
    for name, value in {
        "read_update_state": state,
        "is_git_clone": False,
        "get_update_channel": "stable",
        "fetch_releases": [{"name": "99.0", "published_at": None}],
    }.items():
        monkeypatch.setattr(updater, name, lambda *_a, _v=value, **_k: _v)
    for name in dir(updater):
        if name.startswith("fetch_") and name != "fetch_releases":
            monkeypatch.setattr(updater, name, lambda *_a, **_k: None)
    monkeypatch.setattr(updater, "fetch_branch_sha", lambda _name: "a" * 40)
    monkeypatch.setattr(updater, "consume_api_error", lambda: None)
    monkeypatch.setattr(updater, "_api_get", lambda *_a, **_k: None)
    monkeypatch.setattr(bridge, "_section_animations", dict)
    monkeypatch.setattr(
        web.update_notice, "set_waiting", lambda *mark: marks.append(mark)
    )
    monkeypatch.setattr(web.update_notice, "_waiting", {"version": True})
    bridge.loadData()
    sent = dict(bridge.sent)
    assert "onUpdateData" in sent, bridge.sent
    assert marks == [("version", True)]
    assert sent["onWaitingUpdates"]["version"] is True


def test_the_page_can_install_waiting_sprites_without_checking(bridge, monkeypatch):
    found = {"added": ["a.png"], "modified": [], "deleted": []}
    monkeypatch.setattr(web.update_notice, "_waiting", {"sprites": found})
    bridge.show_waiting_updates()
    assert dict(bridge.sent)["onWaitingUpdates"] == {"version": False, "sprites": found}
    assert bridge._sprite_diff is found


def test_the_developer_warning_stays_hidden_once_asked(bridge, save):
    assert not bridge.getDeveloperWarningHidden()
    assert bridge.setDeveloperWarningHidden(True)
    assert bridge.getDeveloperWarningHidden()
    assert bridge.setDeveloperWarningHidden(False)
    assert not bridge.getDeveloperWarningHidden()


# --- animations ---------------------------------------------------------------

ANIMATION_FILES = UPDATE_PAGE / "animations"
ANIMATION_NAMES = list(web._ANIMATIONS)


def test_every_animation_has_its_files_and_every_file_is_used():
    files = {path.name for path in ANIMATION_FILES.iterdir()}
    assert files == {
        f"{name}.{kind}" for name in ANIMATION_NAMES for kind in ("js", "css")
    }


@pytest.mark.parametrize("name", ANIMATION_NAMES)
def test_animation_keeps_to_its_place(name):
    script, styles = (
        (ANIMATION_FILES / f"{name}.{kind}").read_text(encoding="utf-8")
        for kind in ("js", "css")
    )
    assert set(re.findall(r"window\.([\w$]+(?:\['[\w-]+'\])?) =", script)) == {
        f"updateAnimations['{name}']"
    }
    # The dialogue box says it in words, so a picture is hidden from screen
    # readers. The arrow already is.
    hidden = ("aria-hidden", "ariaHidden", "getElementById('pair-arrow')")
    assert any(mark in script for mark in hidden)
    assert "prefers-reduced-motion" in script + styles
    # A copy of the whole page has no copy of a token that is typed in there.
    if re.search(r"= (app|page)\.cloneNode\(true\)", script):
        assert (
            """'[type="password"]').forEach((field) => { field.value = '';""" in script
        )
    for text in (script, styles):
        assert "console." not in text and "bridge" not in text
        assert not re.search(r"https?://(?!www\.w3\.org/2000/svg)", text)
    # A stylesheet finds a picture from its own folder, one deeper than the page.
    # A wrong path only leaves the picture out, without an error.
    sprites = UPDATE_PAGE.parents[1] / "user_files" / "sprites"
    for path in re.findall(r"""url\(["']?(?!data:|#)([^"')]+)""", styles):
        assert sprites in (ANIMATION_FILES / path).resolve().parents, path
    for path in re.findall(r"(?:\.\./)+user_files/sprites", script):
        assert (UPDATE_PAGE / path).resolve() == sprites, path
    assert not re.search(r"""url\(["']?\$\{(?!new URL\()""", script)


def _places(section):
    return {name for name, places in web._ANIMATIONS.items() if section in places}


def test_every_animation_says_where_it_may_play():
    for name, places in web._ANIMATIONS.items():
        assert name.startswith(places[0] + "-"), "the section it was made for is first"
        assert len(places) == len(set(places))
        assert set(places) <= set(web._ANIMATION_SECTIONS)
        # Pictures that are being downloaded are only in Sprites.
        assert (
            "sprites" not in places[1:] and places[0] != "sprites" or len(places) == 1
        )
    assert all(_places(section) for section in web._ANIMATION_SECTIONS)


def test_stable_shows_only_its_own():
    assert all(name.startswith("stable-") for name in _places("stable"))
    assert len(_places("experimental")) > len(_places("stable"))


def test_every_section_starts_with_a_flagship_of_its_own():
    openings = web._OPENING_ANIMATIONS
    assert set(openings) == set(web._ANIMATION_SECTIONS)
    assert len(set(openings.values())) == len(openings)
    assert all(name in _places(section) for section, name in openings.items())


def test_the_page_knows_every_section_with_animations():
    script = (UPDATE_PAGE / "update_manager.js").read_text(encoding="utf-8")
    table = re.search(r"const ANIMATED = \{(.*?)\};", script, re.S).group(1)
    assert set(re.findall(r": '([\w-]+)'", table)) == set(web._ANIMATION_SECTIONS)


def test_every_section_keeps_its_animation_until_anki_restarts(bridge, monkeypatch):
    played, asked = [], []

    def next_animations(animations, openings):
        assert (animations, openings) == (web._ANIMATIONS, web._OPENING_ANIMATIONS)
        asked.append(len(asked))
        return dict.fromkeys(web._ANIMATION_SECTIONS, f"turn {len(asked)}")

    database = types.SimpleNamespace(
        next_update_animations=next_animations, record_update_animation=played.append
    )
    monkeypatch.setattr(web.services, "db", database)
    first = dict(bridge._section_animations())
    bridge.animationPlayed("sprites-booth")
    bridge.animationPlayed("unknown")
    assert played == ["sprites-booth"], "the turn still counts for the next start"
    assert bridge._section_animations() == first
    assert asked == [0]
    # After a restart it is the turn of others.
    assert web.UpdateManagerBridge(window=None)._section_animations() != first


def test_a_broken_save_still_shows_the_flagships(bridge, monkeypatch):
    monkeypatch.setattr(web.services, "db", None)
    assert bridge._section_animations() == web._OPENING_ANIMATIONS
    bridge.animationPlayed("sprites-booth")
    assert bridge._section_animations() == web._OPENING_ANIMATIONS


# --- "Update Now" in a pop-up outside the page ----------------------------------


@pytest.fixture
def prompt(bridge, monkeypatch):
    """A pop-up that offered 2.9-E. ``wait_over()`` is the end of the page's time."""
    waits, plain = [], []
    timer = types.SimpleNamespace(singleShot=lambda _ms, late: waits.append(late))
    monkeypatch.setattr(web, "QTimer", timer)
    monkeypatch.setattr(updater, "is_git_clone", lambda: False)
    monkeypatch.setattr(updater, "read_update_state", lambda: {})
    monkeypatch.setattr(web, "_ANIMATIONS", {})
    monkeypatch.setattr(web, "_ANIMATION_SECTIONS", ())
    release = {"name": "2.9-E", "zipball_url": "zip", "published_at": None}

    def ask(source_type="release", source_name="2.9-E", release=release):
        bridge.install_from_prompt(
            source_type, source_name, release, lambda: plain.append(source_name)
        )

    def wait_over():
        late, waits[:] = waits[:], []
        for check in late:
            check()

    return types.SimpleNamespace(ask=ask, plain=plain, wait_over=wait_over)


@pytest.mark.parametrize("online", [True, False])
def test_the_page_installs_what_a_pop_up_offered_once(
    bridge, prompt, monkeypatch, online
):
    tag = {"tag_name": "2.9-E", "zipball_url": "zip", "published_at": None}
    _github(monkeypatch, {"releases?per_page=100": [tag]} if online else {})
    bridge.loadData()
    assert not bridge.takePrompted()
    prompt.ask()
    assert not bridge.takePrompted(), "the page has to know the release first"
    bridge.loadData()
    asked = {"source_type": "release", "source_name": "2.9-E"}
    assert bridge.takePrompted() == asked
    assert not bridge.takePrompted()
    # Offline too, after every reload, the page knows it and may install it.
    bridge.loadData()
    for data in [data for name, data in bridge.sent if name == "onUpdateData"][1:]:
        assert [release["name"] for release in data["releases"]] == ["2.9-E"]
    assert bridge._resolve_source("release", "2.9-E")["entry"]["zipball_url"] == "zip"
    prompt.wait_over()
    assert not prompt.plain
    # A pop-up about a branch later on doesn't take it away again.
    prompt.ask("branch", "main", None)
    bridge.loadData()
    assert [release["name"] for release in bridge._releases] == ["2.9-E"]


def test_a_branch_needs_no_release(bridge, prompt, monkeypatch):
    _github(monkeypatch, {})
    prompt.ask("branch", "main", None)
    bridge.loadData()
    assert bridge.takePrompted() == {"source_type": "branch", "source_name": "main"}
    assert bridge._releases == []


@pytest.mark.parametrize("loaded", [False, True])
def test_a_page_that_never_takes_it_can_still_be_updated(
    bridge, prompt, monkeypatch, loaded
):
    """The page didn't load, or its script broke on the data."""
    _github(monkeypatch, {})
    during = []
    bridge.install_from_prompt(
        "branch", "main", None, lambda: during.append(set(bridge._active_operations))
    )
    if loaded:
        bridge.loadData()
    prompt.wait_over()
    prompt.wait_over()
    # The page can't start a second install while the plain window is at work.
    assert during == [{"install"}]
    assert not bridge.takePrompted() and not bridge._active_operations


def test_a_busy_page_keeps_its_time(bridge, prompt, monkeypatch):
    _github(monkeypatch, {})
    prompt.ask()
    bridge._active_operations.add("sprites-check")
    prompt.wait_over()
    prompt.wait_over()
    assert not prompt.plain
    bridge._active_operations.clear()
    running = [True]
    bridge._sprite_thread = types.SimpleNamespace(isRunning=lambda: running[0])
    prompt.wait_over()
    assert not prompt.plain
    running[0] = False
    prompt.wait_over()
    assert prompt.plain == ["2.9-E"]


def test_data_that_cannot_load_never_stops_an_update(bridge, prompt, monkeypatch):
    def broken():
        raise RuntimeError("damaged state")

    monkeypatch.setattr(updater, "is_git_clone", broken)
    _github(monkeypatch, {})
    prompt.ask()
    bridge.loadData()
    assert prompt.plain == ["2.9-E"]
    prompt.wait_over()
    assert prompt.plain == ["2.9-E"], "it is installed once"


def test_closing_the_window_calls_off_what_has_not_begun(bridge, prompt, monkeypatch):
    """Also when the data is there and the page only waits for something else."""
    _github(monkeypatch, {})
    prompt.ask()
    bridge.loadData()
    bridge.forget_prompt()
    prompt.wait_over()
    assert not prompt.plain and not bridge.takePrompted()


def test_a_pop_up_never_starts_a_second_install(bridge, prompt, monkeypatch):
    _github(monkeypatch, {})
    bridge._active_operations.add("install")
    prompt.ask()
    bridge.loadData()
    prompt.wait_over()
    assert not prompt.plain and not bridge.takePrompted()


@pytest.mark.parametrize("error", ["", "rejected"])
def test_a_token_check_never_leaves_a_pop_up_waiting(
    bridge, prompt, monkeypatch, error
):
    """The page doesn't load while a token is checked, so it has to afterwards."""
    _github(monkeypatch, {})
    monkeypatch.setattr(web.github_api, "change_token", lambda token: error)
    _HeldQueryOp.started = []
    monkeypatch.setattr(web, "QueryOp", _HeldQueryOp)
    bridge.setGitHubToken("token")
    prompt.ask()
    bridge.loadData()
    assert len(_HeldQueryOp.started) == 1
    monkeypatch.setattr(web, "QueryOp", _QueryOp)
    _HeldQueryOp.started[0].finish()
    assert bridge.takePrompted()


@pytest.mark.parametrize("on_screen", [True, False, "minimized"])
@pytest.mark.parametrize("works", [True, False, "breaks"])
def test_an_install_that_ends_out_of_sight_is_reported(
    bridge, save, installer, monkeypatch, on_screen, works
):
    """#1342: a failed install says so even when no one watches the page.
    A finished one does not pop a system modal — the page's own "Update
    complete" line is there the moment the player looks."""
    told = []
    ui = types.SimpleNamespace(notify=lambda level, text: told.append((level, text)))
    monkeypatch.setattr(web.services, "ui", ui, raising=False)
    bridge._window.webview_update.isVisible = lambda: bool(on_screen)
    bridge._window.isMinimized = lambda: on_screen == "minimized"
    installer.works = works
    if works == "breaks":
        monkeypatch.setattr(updater, "apply_update", None)
    bridge.installUpdate("release", "2.6.0")
    works = works is True
    if on_screen is True or works:
        assert not told
    else:
        [(level, text)] = told
        assert level == "warning"


@pytest.mark.parametrize("works", [True, False, "breaks"])
def test_other_windows_wait_while_an_install_is_on_screen(
    bridge, save, installer, monkeypatch, works
):
    clock, seen = [100.0], [True]
    now = types.SimpleNamespace(monotonic=lambda: clock[0], time=lambda: 0.0)
    monkeypatch.setattr(web, "time", now)
    monkeypatch.setattr(web, "QTimer", types.SimpleNamespace(singleShot=lambda *_: 0))
    bridge._window.webview_update.isVisible = lambda: seen[0]
    watching = web.services._update_on_screen
    assert not watching()
    bridge.install_from_prompt("branch", "main", None, None)
    assert watching(), "it also waits for the page to load"
    bridge._prompted = None
    bridge._active_operations.add("install")
    clock[0] += 500
    assert watching()
    seen[0] = False
    assert not watching(), "closed, there is nothing to cover"
    seen[0] = True
    assert watching()
    bridge._active_operations.clear()
    assert not watching()
    # The end of a real install. Nothing asked while it ran.
    installer.works = works
    if works == "breaks":
        monkeypatch.setattr(updater, "apply_update", None)
    bridge.installUpdate("release", "2.6.0")
    clock[0] += web._ENDING_SECONDS - 1
    assert watching(), "the animation still ends"
    clock[0] += 1
    assert not watching()

    def deleted():
        raise RuntimeError("wrapped C/C++ object has been deleted")

    bridge._active_operations.add("install")
    bridge._window.webview_update.isVisible = deleted
    assert not watching()
