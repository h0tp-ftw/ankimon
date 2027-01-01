from __future__ import annotations

import os

import pytest

from Ankimon.social.client import SocialClient

E2E_URL = os.environ.get("ANKIMON_E2E_URL")
E2E_HEADER = os.environ.get("ANKIMON_E2E_HEADER", "dev-local")

pytestmark = pytest.mark.skipif(
    not E2E_URL,
    reason="Set ANKIMON_E2E_URL (local Docker backend) to run live social E2E tests",
)


def test_two_trainers_invite_and_gift_roundtrip() -> None:
    assert E2E_URL is not None
    alice = SocialClient(base_url=E2E_URL, client_header=E2E_HEADER)
    bob = SocialClient(base_url=E2E_URL, client_header=E2E_HEADER)

    alice_reg = alice.register("AliceE2E")
    bob_reg = bob.register("BobE2E")

    invite = alice.create_invite()
    bob.redeem_invite(invite["invite_code"])

    _, alice_state = alice.get_social_state()
    assert alice_state is not None
    assert any(f["user_id"] == bob_reg["user_id"] for f in alice_state["friends"])

    alice.send_gift(bob_reg["user_id"])
    _, bob_state = bob.get_social_state()
    assert bob_state is not None
    assert len(bob_state["unclaimed_gifts"]) >= 1

    claimed = bob.claim_gifts()
    assert len(claimed.get("claimed", [])) >= 1

    bob.remove_friend(alice_reg["user_id"])
