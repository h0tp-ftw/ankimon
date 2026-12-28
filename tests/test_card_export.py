"""Saving the exported trainer card. ``probe_real_profile`` covers the rest in Qt."""

import importlib.util
from datetime import date
from pathlib import Path

import pytest

MODULE = (
    Path(__file__).resolve().parents[1]
    / "src/Ankimon/ankimon_profile_web/card_export.py"
)
spec = importlib.util.spec_from_file_location("_card_export_test", MODULE)
card_export = importlib.util.module_from_spec(spec)
spec.loader.exec_module(card_export)


def test_every_card_gets_its_own_file(tmp_path):
    folder = tmp_path / "Pictures" / "Ankimon"
    saved = [card_export.save_png(png, "Rowan", folder) for png in (b"one", b"two")]
    today = date.today().isoformat()
    assert [p.name for p in saved] == [f"Rowan {today}.png", f"Rowan {today} (2).png"]
    assert [p.read_bytes() for p in saved] == [b"one", b"two"]


@pytest.mark.parametrize(
    "name, expected",
    [
        ("../../etc/passwd", "etcpasswd"),
        ("C:\\Users\\Ash", "CUsersAsh"),
        ("Zoë & サトシ", "Zoë & サトシ"),
        ("हिन्दी", "हिन्दी"),
        ("Ash. . ", "Ash"),
        ("Two\nlines", "Twolines"),
        ("A" * 300, "A" * 60),
        ("???", "Trainer"),
        (None, "Trainer"),
    ],
)
def test_a_trainer_name_is_safe_as_a_file_name(tmp_path, name, expected):
    path = card_export.save_png(b"png", name, tmp_path)
    assert path.parent == tmp_path
    assert path.name == f"{expected} {date.today().isoformat()}.png"


def test_a_full_disk_leaves_no_broken_picture(tmp_path, monkeypatch):
    class FullDisk:
        def __init__(self, path, mode):
            self.file = open(path, mode)

        def __enter__(self):
            return self

        def __exit__(self, *_):
            self.file.close()

        def write(self, png):
            self.file.write(png[:3])
            raise OSError(28, "No space left on device")

    monkeypatch.setattr(card_export, "open", FullDisk, raising=False)
    with pytest.raises(OSError, match="No space"):
        card_export.save_png(b"picture", "Rowan", tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_only_sprite_folders_are_read(tmp_path):
    addon, user = tmp_path / "addon", tmp_path / "user_files"

    def find(url):
        return card_export.picture_file(url, addon, user)

    trainers = addon.resolve() / "addon_sprites" / "trainers"
    assert find("../addon_sprites/trainers/ash.png") == trainers / "ash.png"
    badges = user.resolve() / "sprites" / "badges"
    assert find("../user_files/sprites/badges/1.png") == badges / "1.png"
    for url in (
        "../addon_sprites/trainers/../../../secret.png",
        "../user_files/sprites/../ankimon.db",
        "file:///etc/passwd",
        # Windows would look for these on the network and on another drive.
        "../user_files/sprites/\\\\host\\share\\1.png",
        "../user_files/sprites///host/share/1.png",
        "../user_files/sprites/D:1.png",
        "",
        None,
    ):
        assert find(url) is None


def test_external_sprite_file_url_is_read_only_from_configured_sprite_folder(
    tmp_path, monkeypatch
):
    addon, user = tmp_path / "addon", tmp_path / "external user_files"
    sprite = user / "sprites" / "front_default" / "725.png"
    sprite.parent.mkdir(parents=True)
    sprite.write_bytes(b"sprite")
    url = sprite.as_uri()
    monkeypatch.setattr(card_export, "_data_url", lambda path: path)

    assert card_export.picture_file(url, addon, user) == sprite.resolve()
    assert card_export.card_images({"sprite_url": url}, addon, user) == {
        url: str(sprite.resolve())
    }

    for outside in (
        (tmp_path / "outside.png").as_uri(),
        sprite.as_uri() + "?unexpected=1",
        "file://remote-host" + sprite.as_posix(),
        "file://[invalid",
        123,
    ):
        assert card_export.picture_file(outside, addon, user) is None


@pytest.mark.parametrize(
    "url",
    [
        "file:////server/share/sprites/front.png",
        "file:///%5C%5Cserver%5Cshare%5Csprites%5Cfront.png",
    ],
)
def test_hostless_unc_file_url_is_rejected_before_path_resolution(
    monkeypatch, tmp_path, url
):
    resolved = []
    original_resolve = Path.resolve

    def observe_resolve(path, *args, **kwargs):
        resolved.append(str(path))
        return original_resolve(path, *args, **kwargs)

    monkeypatch.setattr(Path, "resolve", observe_resolve)
    monkeypatch.setattr(
        card_export, "url2pathname", lambda _path: r"\\server\share\sprites\front.png"
    )

    assert (
        card_export.picture_file(
            url,
            tmp_path / "addon",
            tmp_path / "user",
        )
        is None
    )
    assert not any(path.startswith(("\\\\", "//")) for path in resolved)


def test_configured_unc_file_url_must_match_root_before_resolution():
    from urllib.parse import urlsplit

    configured = r"\\sprite-server\ankimon\user_files"
    inside = urlsplit("file://sprite-server/ankimon/user_files/sprites/front.png")
    other_server = urlsplit("file://other-server/ankimon/user_files/sprites/front.png")
    outside = urlsplit("file://sprite-server/ankimon/private/front.png")

    assert card_export._configured_unc_path(inside, configured) == (
        r"\\sprite-server\ankimon\user_files\sprites\front.png"
    )
    assert card_export._configured_unc_path(other_server, configured) is None
    assert card_export._configured_unc_path(outside, configured) is None
