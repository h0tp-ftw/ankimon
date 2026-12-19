"""Discord renders at most two activity buttons and rejects the whole activity
(no presence at all) when more are sent, so the list in discord_function must
never grow past two. These tests fail loudly if someone adds a third entry.

The stub environment and ``DiscordPresence`` helper live with the other
presence tests; they are shared rather than duplicated here.
"""

import types

from test_discord_presence_threading import _patch_clock, _presence_without_init
from test_discord_presence_threading import discord_env  # noqa: F401  (pytest fixture)

#: Discord's documented cap on ``activity.buttons``.
DISCORD_MAX_ACTIVITY_BUTTONS = 2


def test_presence_buttons_stay_within_discords_limit(discord_env):  # noqa: F811
    buttons = discord_env.module.PRESENCE_BUTTONS

    assert 0 < len(buttons) <= DISCORD_MAX_ACTIVITY_BUTTONS, (
        f"Discord rejects an activity with more than "
        f"{DISCORD_MAX_ACTIVITY_BUTTONS} buttons, so PRESENCE_BUTTONS has "
        f"{len(buttons)} entries: {[b['label'] for b in buttons]}"
    )
    for button in buttons:
        # Discord's documented field limits: label 1-32 chars, url 1-512.
        assert 1 <= len(button["label"]) <= 32
        assert 1 <= len(button["url"]) <= 512
        assert button["url"].startswith("https://")


def test_worker_update_sends_no_more_than_two_buttons(discord_env, monkeypatch):
    """The periodic update is the call that carries the buttons every 30s."""
    _patch_clock(discord_env, monkeypatch)
    captured = []

    def _update(**kwargs):
        captured.append(kwargs)
        # End the worker loop after one iteration instead of waiting 30s.
        instance.loop = False

    rpc = types.SimpleNamespace(update=_update, close=lambda: None)
    instance = _presence_without_init(discord_env, loop=True, RPC=rpc)

    instance.update_presence()

    assert len(captured) == 1
    buttons = captured[0]["buttons"]
    assert len(buttons) <= DISCORD_MAX_ACTIVITY_BUTTONS
    assert buttons == discord_env.module.PRESENCE_BUTTONS


def test_break_time_update_sends_no_more_than_two_buttons(discord_env):
    """stop_presence() re-sends the buttons so they survive a break."""
    captured = []
    rpc = types.SimpleNamespace(
        update=lambda **kwargs: captured.append(kwargs), close=lambda: None
    )
    instance = _presence_without_init(discord_env, loop=True, RPC=rpc)

    instance.stop_presence()
    # The main-thread hook hands the RPC call to Anki's taskman.
    for callback in discord_env.taskman.callbacks:
        callback()

    assert len(captured) == 1
    assert captured[0]["state"].startswith("Break time!")
    buttons = captured[0]["buttons"]
    assert len(buttons) <= DISCORD_MAX_ACTIVITY_BUTTONS
    assert buttons == discord_env.module.PRESENCE_BUTTONS
