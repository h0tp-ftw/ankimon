import type { SocialState } from "./types";

declare global {
  interface Window {
    pycmd?: (cmd: string) => void;
  }
}

export const isAnki = (): boolean => typeof window.pycmd === "function";

let devState: SocialState = {
  user_id: "me",
  display_name: "liwoe",
  tag_code: "0420",
  state_version: 1,
  gifts_sent_today: 2,
  daily_gift_send_cap: 5,
  unclaimed_gifts: [
    { gift_id: "g1", sender_id: "1", utc_day: "2026-12-31", created_at: "", streak_expires_at: "" },
  ],
  unclaimed_hyper_rewards: 0,
  unclaimed_lucky_rewards: 0,
  friends: [
    {
      user_id: "1",
      display_name: "Alice",
      tag_code: "1337",
      trainer_sprite: "acetrainer-gen3",
      buddy_pokemon: { species_id: 197, name: "Umbreon", shiny: true, level: 64 },
      streak_days: 104,
      friendship_days: 104,
      friendship_tier: "hyper",
      flame_days: 19,
      flame_at_risk: false,
      is_hyper_friend: true,
      is_lucky_friend: true,
      gift_sent_today: false,
    },
    {
      user_id: "2",
      display_name: "Kenji",
      tag_code: "8812",
      trainer_sprite: "aaron",
      buddy_pokemon: { species_id: 149, name: "Dragonite", shiny: false, level: 58 },
      streak_days: 42,
      friendship_days: 42,
      friendship_tier: "ultra",
      flame_days: 3,
      flame_at_risk: true,
      is_hyper_friend: false,
      is_lucky_friend: false,
      gift_sent_today: true,
    },
    {
      user_id: "3",
      display_name: "Bob",
      tag_code: "2049",
      trainer_sprite: "acetrainer-gen4",
      buddy_pokemon: { species_id: 448, name: "Lucario", shiny: false, level: 47 },
      streak_days: 12,
      friendship_days: 12,
      friendship_tier: "great",
      flame_days: 5,
      flame_at_risk: false,
      is_hyper_friend: false,
      is_lucky_friend: false,
      gift_sent_today: false,
    },
    {
      user_id: "4",
      display_name: "Clara",
      tag_code: "4102",
      trainer_sprite: "acerola-masters",
      buddy_pokemon: { species_id: 282, name: "Gardevoir", shiny: false, level: 52 },
      streak_days: 5,
      friendship_days: 5,
      friendship_tier: "good",
      flame_days: 12,
      flame_at_risk: false,
      is_hyper_friend: false,
      is_lucky_friend: false,
      gift_sent_today: false,
    },
    {
      user_id: "5",
      display_name: "Maya",
      tag_code: "9001",
      trainer_sprite: "acetrainer-gen3rs",
      buddy_pokemon: { species_id: 384, name: "Rayquaza", shiny: false, level: 70 },
      streak_days: 61,
      friendship_days: 61,
      friendship_tier: "ultra",
      flame_days: 31,
      flame_at_risk: false,
      is_hyper_friend: false,
      is_lucky_friend: false,
      gift_sent_today: true,
    },
  ],
};

function emit(name: string, detail: unknown) {
  window.dispatchEvent(new CustomEvent(name, { detail }));
}

export function sendToAnki(action: string, payload?: Record<string, unknown>): void {
  const cmd =
    payload !== undefined
      ? `social:${action}:${JSON.stringify(payload)}`
      : `social:${action}`;

  if (window.pycmd) {
    window.pycmd(cmd);
    return;
  }

  // Standalone browser preview only (never runs inside Anki)
  if (action === "ready" || action === "refresh") {
    emit("social:state", structuredClone(devState));
  } else if (action === "send_gift" && payload?.recipient_id) {
    devState.gifts_sent_today = Math.min(devState.daily_gift_send_cap, devState.gifts_sent_today + 1);
    devState.friends = devState.friends.map((f) =>
      f.user_id === payload.recipient_id
        ? { ...f, gift_sent_today: true, flame_at_risk: false, flame_days: f.flame_days + 1 }
        : f
    );
    emit("social:state", structuredClone(devState));
  } else if (action === "claim_gifts") {
    const count = devState.unclaimed_gifts.length;
    devState.unclaimed_gifts = [];
    emit("social:toast", { message: `Claimed ${count} gift${count === 1 ? "" : "s"}!` });
    emit("social:state", structuredClone(devState));
  } else if (action === "create_invite") {
    emit("social:invite", {
      invite_code: "K7M9P2X4Q8",
      expires_at: new Date(Date.now() + 86400e3).toISOString(),
    });
  } else if (action === "remove_friend" && payload?.friend_id) {
    devState.friends = devState.friends.filter((f) => f.user_id !== payload.friend_id);
    emit("social:state", structuredClone(devState));
  }
}
