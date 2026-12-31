import type { SocialState } from "./types";

declare global {
  interface Window {
    pycmd?: (cmd: string) => void;
  }
}

export const isAnki = (): boolean => typeof window.pycmd === "function";

function dispatchToPycmd(cmd: string, retries = 10): void {
  if (typeof window.pycmd === "function") {
    window.pycmd(cmd);
    return;
  }
  if (retries > 0) {
    setTimeout(() => dispatchToPycmd(cmd, retries - 1), 50);
  }
}

const DEV_MOCK_STATE: SocialState = {
  user_id: "me",
  display_name: "liwoe",
  tag_code: "0420",
  state_version: 1,
  gifts_sent_today: 2,
  daily_gift_send_cap: 5,
  unclaimed_gifts: [
    {
      gift_id: "g1",
      sender_id: "u1",
      utc_day: "2026-12-31",
      created_at: new Date().toISOString(),
      streak_expires_at: new Date(Date.now() + 3600e3 * 8).toISOString(),
    },
  ],
  unclaimed_hyper_rewards: 0,
  unclaimed_lucky_rewards: 0,
  friends: [
    {
      user_id: "u1",
      display_name: "Morganite",
      tag_code: "4991",
      trainer_sprite: "acetrainer-gen3",
      buddy_pokemon: { species_id: 4, name: "Charmander", shiny: false, level: 14 },
      streak_days: 4,
      friendship_days: 4,
      friendship_tier: "good",
      flame_days: 4,
      flame_at_risk: false,
      is_hyper_friend: false,
      is_lucky_friend: false,
      gift_sent_today: true,
    },
    {
      user_id: "u2",
      display_name: "Sarah",
      tag_code: "8812",
      trainer_sprite: "lass-gen4",
      buddy_pokemon: { species_id: 197, name: "Umbreon", shiny: true, level: 52 },
      streak_days: 108,
      friendship_days: 108,
      friendship_tier: "hyper",
      flame_days: 19,
      flame_at_risk: true,
      is_hyper_friend: true,
      is_lucky_friend: true,
      gift_sent_today: false,
    },
  ],
};

export function sendToAnki(action: string, payload?: Record<string, unknown>): void {
  const cmd =
    payload !== undefined
      ? `social:${action}:${JSON.stringify(payload)}`
      : `social:${action}`;

  if (typeof window.pycmd === "function") {
    window.pycmd(cmd);
    return;
  }

  if (import.meta.env.DEV) {
    if (action === "ready" || action === "refresh") {
      window.dispatchEvent(
        new CustomEvent("social:state", { detail: structuredClone(DEV_MOCK_STATE) })
      );
    } else if (action === "create_invite") {
      window.dispatchEvent(
        new CustomEvent("social:invite", {
          detail: {
            invite_code: "K7M9P2X4Q8",
            expires_at: new Date(Date.now() + 86400e3).toISOString(),
          },
        })
      );
    } else if (action === "send_gift") {
      window.dispatchEvent(new CustomEvent("social:gift_sent"));
    } else if (action === "claim_gifts") {
      window.dispatchEvent(
        new CustomEvent("social:claimed", {
          detail: { claimed: [{ reward: { pokedollars: 500, item: "Friend Ball" } }] },
        })
      );
    }
    return;
  }

  dispatchToPycmd(cmd);
}
