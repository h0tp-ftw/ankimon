<script lang="ts">
  import { slide } from "svelte/transition";
  import { social } from "../lib/social.svelte";
  import { TIER_META, tierProgressPercent } from "../lib/tiers";
  import type { FriendEntry } from "../lib/types";
  import PixelIcon from "./PixelIcon.svelte";

  interface Props {
    friend: FriendEntry;
  }

  let { friend }: Props = $props();

  const meta = $derived(TIER_META[friend.friendship_tier]);
  const pct = $derived(tierProgressPercent(friend.friendship_tier, friend.friendship_days));
  const confirming = $derived(social.confirmRemoveId === friend.user_id);
</script>

<div
  transition:slide={{ duration: 140 }}
  class="border-t border-[var(--border-subtle)] bg-[var(--bg-input)] px-3 py-2.5 text-[11px] text-[var(--text-muted)]"
>
  <!-- Tag + Total Days -->
  <div class="flex items-center justify-between gap-2">
    <button
      type="button"
      onclick={() =>
        social.copyText(`${friend.display_name}#${friend.tag_code}`, "Friend tag copied")}
      title="Copy trainer tag"
      class="flex cursor-pointer items-center gap-1 border-0 bg-transparent p-0 font-mono text-[11px] text-[var(--text-secondary)] hover:text-[var(--accent-blue)]"
    >
      <span>{friend.display_name}#{friend.tag_code}</span>
      <PixelIcon name="copy" class="h-3 w-3 opacity-70" />
    </button>

    <span class="font-medium text-[var(--text-secondary)] tabular-nums">
      {friend.friendship_days}d total
    </span>
  </div>

  <!-- Ankimon-style Pixel Friendship Meter -->
  {#if meta?.nextAt}
    <div class="mt-2">
      <div class="px-meter">
        <div class="px-meter-fill" style="width: {pct}%"></div>
      </div>
      <div class="mt-1 flex items-center justify-between text-[10.5px]">
        <span>Next: <strong class="font-semibold text-[var(--text-secondary)]">{meta.nextLabel}</strong></span>
        <span class="tabular-nums">{friend.friendship_days}/{meta.nextAt}d</span>
      </div>
    </div>
  {:else}
    <div class="mt-2 flex items-center gap-1.5 text-[10.5px] font-semibold text-[var(--accent-lucky)]">
      <PixelIcon name="sparkle" class="h-3 w-3" />
      <span>Max Tier · 5% daily Lucky Friend chance</span>
    </div>
  {/if}

  <!-- Flame risk hint + 2-step Remove -->
  <div class="mt-2.5 flex items-center justify-between gap-2 border-t border-[var(--border-subtle)]/70 pt-2">
    <span class="text-[10.5px] text-[var(--text-muted)]">
      {#if friend.flame_at_risk}
        <span class="font-semibold text-[var(--accent-lucky)]">Streak expires at UTC midnight</span>
      {:else if friend.flame_days > 0}
        Study streak: {friend.flame_days}d
      {:else}
        Exchange gifts to start a flame
      {/if}
    </span>

    <button
      type="button"
      onclick={() => social.requestRemove(friend.user_id)}
      class="cursor-pointer border-0 px-1.5 py-0.5 text-[10.5px] font-semibold transition-colors {confirming
        ? 'bg-[var(--accent-danger)] text-white'
        : 'bg-transparent text-[var(--text-muted)] hover:bg-[var(--accent-danger-soft)] hover:text-[var(--accent-danger)]'}"
    >
      {confirming ? "Confirm remove" : "Remove"}
    </button>
  </div>
</div>
