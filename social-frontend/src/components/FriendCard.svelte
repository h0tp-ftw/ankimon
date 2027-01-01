<script lang="ts">
  import { social } from "../lib/social.svelte";
  import { resolveBuddySprite, resolveTrainerSprite } from "../lib/sprites";
  import { TIER_META } from "../lib/tiers";
  import type { FriendEntry } from "../lib/types";
  import FriendDrawer from "./FriendDrawer.svelte";
  import PixelIcon from "./PixelIcon.svelte";

  interface Props {
    friend: FriendEntry;
  }

  let { friend }: Props = $props();

  let trainerBroken = $state(false);
  let buddyBroken = $state(false);

  const expanded = $derived(social.expandedId === friend.user_id);
  const trainerUrl = $derived(resolveTrainerSprite(social.state, friend));
  const buddyUrl = $derived(resolveBuddySprite(social.state, friend));
  const tier = $derived(TIER_META[friend.friendship_tier]);

  const cardFrame = $derived(
    friend.is_lucky_friend
      ? "px-box-lucky"
      : expanded
        ? "px-box-blue"
        : ""
  );
</script>

<article
  class="px-box {cardFrame} bg-[var(--bg-card)] transition-colors hover:bg-[var(--bg-card-hover)]"
>
  <div class="flex items-center justify-between gap-2 px-2 py-2">
    <!-- Left interactive area opens FriendDrawer -->
    <button
      type="button"
      aria-expanded={expanded}
      onclick={() => social.toggleExpand(friend.user_id)}
      class="flex min-w-0 flex-1 cursor-pointer items-center gap-2 border-0 bg-transparent p-0 text-left"
    >
      <!-- Trainer + Buddy Diorama -->
      <div class="relative flex h-11 w-[58px] shrink-0 items-end justify-center">
        <div class="pointer-events-none absolute right-1 bottom-0 left-1 h-1.5 bg-[var(--bg-pill)]/90"></div>

        {#if trainerUrl && !trainerBroken}
          <img
            src={trainerUrl}
            alt={friend.display_name}
            onerror={() => (trainerBroken = true)}
            class="pixel-sprite relative z-10 h-10 w-auto max-w-[32px] object-contain object-bottom"
          />
        {:else}
          <div class="relative z-10 flex h-8 w-8 items-center justify-center border border-[var(--border-subtle)] bg-[var(--bg-pill)] text-[11px] font-bold text-[var(--text-secondary)]">
            {friend.display_name.slice(0, 1).toUpperCase()}
          </div>
        {/if}

        {#if buddyUrl && !buddyBroken}
          <div class="relative z-20 -ml-2.5 flex items-end">
            <img
              src={buddyUrl}
              alt={friend.buddy_pokemon?.name ?? "Buddy"}
              onerror={() => (buddyBroken = true)}
              class="pixel-sprite h-8 w-8 object-contain object-bottom"
            />
            {#if friend.buddy_pokemon?.shiny}
              <span title="Shiny Buddy" class="absolute -top-1 -right-0.5 text-[var(--accent-lucky)]">
                <PixelIcon name="sparkle" class="h-2.5 w-2.5" />
              </span>
            {/if}
          </div>
        {/if}
      </div>

      <!-- Friend Identity & Buddy Metadata -->
      <div class="min-w-0 flex-1">
        <div class="flex items-center gap-1">
          <span class="truncate text-[13px] font-semibold leading-tight text-[var(--text-main)]">
            {friend.display_name}
          </span>
          {#if friend.is_lucky_friend}
            <span title="Lucky Friend" class="shrink-0 text-[var(--accent-lucky)]">
              <PixelIcon name="sparkle" class="h-3 w-3" />
            </span>
          {/if}
        </div>

        <div class="mt-1 flex items-center gap-1.5">
          <span class="px-1.5 py-[1px] text-[10px] font-semibold leading-tight {tier?.badgeClass ?? ''}">
            {tier?.short ?? "Friend"}
          </span>
          {#if friend.buddy_pokemon}
            <span class="truncate text-[11px] text-[var(--text-muted)]">
              {friend.buddy_pokemon.name} Lv.{friend.buddy_pokemon.level}
            </span>
          {/if}
        </div>
      </div>
    </button>

    <!-- Right Controls: Flame + Gift Action -->
    <div class="flex shrink-0 items-center gap-1.5">
      {#if friend.flame_days > 0}
        <div
          title={friend.flame_at_risk
            ? "Streak at risk — exchange a gift before UTC midnight!"
            : `${friend.flame_days}-day study streak`}
          class="flex items-center gap-0.5 px-1.5 py-0.5 text-[11px] font-bold tabular-nums {friend.flame_at_risk
            ? 'animate-pulse bg-[var(--accent-lucky-soft)] text-[var(--accent-lucky)]'
            : 'bg-[var(--accent-flame-soft)] text-[var(--accent-flame)]'}"
        >
          <PixelIcon name="flame" class="h-3 w-3" />
          <span>{friend.flame_days}</span>
        </div>
      {/if}

      {#if friend.gift_sent_today}
        <span
          title="Gift sent today"
          class="flex h-7 w-7 items-center justify-center bg-[var(--accent-sage-soft)] text-[var(--accent-sage)]"
        >
          <PixelIcon name="check" class="h-3.5 w-3.5" />
        </span>
      {:else}
        <button
          type="button"
          disabled={social.giftCapReached || social.busy}
          onclick={() => social.sendGift(friend)}
          title={social.giftCapReached ? "Daily gift limit reached" : "Send daily gift"}
          aria-label="Send daily gift to {friend.display_name}"
          class="px-box px-btn h-7 w-7 text-[var(--text-secondary)] hover:text-[var(--accent-blue)]"
        >
          <PixelIcon name="gift" class="h-3.5 w-3.5" />
        </button>
      {/if}
    </div>
  </div>

  <!-- Drop-out detail drawer -->
  {#if expanded}
    <FriendDrawer {friend} />
  {/if}
</article>
