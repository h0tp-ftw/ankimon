import type { FriendshipTier } from "./types";

export interface TierMeta {
  label: string;
  short: string;
  badgeClass: string;
  nextAt: number | null;
  nextLabel: string | null;
}

export const TIER_META: Record<FriendshipTier, TierMeta> = {
  good: {
    label: "Good Friend",
    short: "Good",
    badgeClass: "bg-[var(--bg-pill)] text-[var(--text-secondary)]",
    nextAt: 7,
    nextLabel: "Great Friend",
  },
  great: {
    label: "Great Friend",
    short: "Great",
    badgeClass: "bg-sky-600/12 text-sky-700 dark:text-sky-300",
    nextAt: 30,
    nextLabel: "Ultra Friend",
  },
  ultra: {
    label: "Ultra Friend",
    short: "Ultra",
    badgeClass: "bg-indigo-600/12 text-indigo-700 dark:text-indigo-300",
    nextAt: 100,
    nextLabel: "Hyper Friend",
  },
  hyper: {
    label: "Hyper Friend",
    short: "Hyper",
    badgeClass: "bg-[var(--accent-lucky-soft)] text-[var(--accent-lucky)]",
    nextAt: null,
    nextLabel: null,
  },
};

export function tierProgressPercent(tier: FriendshipTier, days: number): number {
  const nextAt = TIER_META[tier]?.nextAt;
  if (!nextAt) return 100;
  return Math.max(0, Math.min(100, Math.round((days / nextAt) * 100)));
}

export function formatClaimedSummary(payload: Record<string, unknown>): string {
  const claimed = Array.isArray(payload.claimed) ? payload.claimed : [];
  const rewards = Array.isArray(payload.rewards) ? payload.rewards : [];
  const count = claimed.length || rewards.length;
  if (count === 0) return "Rewards claimed!";

  let coins = 0;
  const items: string[] = [];
  const entries = claimed.length
    ? claimed.map((c: any) => c?.reward ?? {})
    : rewards;

  for (const entry of entries as Record<string, unknown>[]) {
    if (typeof entry?.pokedollars === "number") coins += entry.pokedollars;
    if (typeof entry?.coins === "number") coins += entry.coins;
    if (
      typeof entry?.amount === "number" &&
      (entry?.type === "pokedollars" || entry?.kind === "coins")
    ) {
      coins += entry.amount;
    }
    if (typeof entry?.item === "string") items.push(entry.item);
    if (typeof entry?.item_name === "string") items.push(entry.item_name);
  }

  const parts: string[] = [];
  if (coins > 0) parts.push(`+${coins.toLocaleString("en-US")}¥`);
  if (items.length > 0) {
    parts.push(
      items.slice(0, 2).join(", ") +
      (items.length > 2 ? ` +${items.length - 2}` : "")
    );
  }

  return parts.length > 0
    ? `Opened ${count} gift${count === 1 ? "" : "s"}: ${parts.join(" · ")}`
    : `Claimed ${count} reward${count === 1 ? "" : "s"}!`;
}
