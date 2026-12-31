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

// Dev-only browser preview mock (tree-shaken out of `npm run build`)
const DEV_MOCK_STATE: SocialState = {
  user_id: "me",
  display_name: "liwoe",
  tag_code: "0420",
  state_version: 1,
  gifts_sent_today: 2,
  daily_gift_send_cap: 5,
  unclaimed_gifts: [],
  unclaimed_hyper_rewards: 0,
  unclaimed_lucky_rewards: 0,
  friends: [],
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

  // Only used when running `npm run dev` in a standalone browser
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
    }
    return;
  }

  // Production inside Anki: retry briefly if pycmd is still attaching
  dispatchToPycmd(cmd);
}
