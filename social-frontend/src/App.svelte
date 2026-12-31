<script lang="ts">
  import { onMount } from "svelte";
  import { sendToAnki } from "./lib/bridge";
  import type {
    FriendEntry,
    FriendshipTier,
    InviteResponse,
    SocialState,
  } from "./lib/types";

  type FilterTab = "all" | "streaks" | "gifts";

  let socialState = $state<SocialState | null>(null);
  let unregistered = $state(false);
  let unregisteredReason = $state<string | null>(null);
  let offlineInfo = $state<{ message: string; base_url?: string } | null>(null);
  let loading = $state(true);
  let refreshing = $state(false);

  let query = $state("");
  let activeTab = $state<FilterTab>("all");
  let expandedId = $state<string | null>(null);
  let confirmRemoveId = $state<string | null>(null);

  let showAddModal = $state(false);
  let inviteCodeInput = $state("");
  let generatedInvite = $state<InviteResponse | null>(null);
  let registerName = $state("");
  let busy = $state(false);
  let toast = $state<{ text: string; tone: "ok" | "error" | "reward" } | null>(null);

  const TIER_META: Record<
    FriendshipTier,
    { label: string; short: string; pill: string; nextAt: number | null; nextLabel: string | null }
  > = {
    good: {
      label: "Good Friend",
      short: "Good",
      pill: "bg-stone-500/12 text-[var(--text-secondary)]",
      nextAt: 7,
      nextLabel: "Great Friend",
    },
    great: {
      label: "Great Friend",
      short: "Great",
      pill: "bg-teal-600/12 text-teal-800 dark:text-teal-300",
      nextAt: 30,
      nextLabel: "Ultra Friend",
    },
    ultra: {
      label: "Ultra Friend",
      short: "Ultra",
      pill: "bg-indigo-600/12 text-indigo-800 dark:text-indigo-300",
      nextAt: 100,
      nextLabel: "Hyper Friend",
    },
    hyper: {
      label: "Hyper Friend",
      short: "Hyper",
      pill: "bg-amber-500/16 text-amber-800 dark:text-amber-300",
      nextAt: null,
      nextLabel: null,
    },
  };

  function trainerSrc(friend: FriendEntry): string | null {
    const key = (friend.trainer_sprite || "acetrainer-gen3").replace(/\.png$/i, "");
    return (
      socialState?.sprites?.trainers[key] ??
      socialState?.sprites?.trainers["acetrainer-gen3"] ??
      null
    );
  }

  function buddySrc(friend: FriendEntry): string | null {
    const b = friend.buddy_pokemon;
    if (!b) return null;
    const key = `${b.species_id}:${b.shiny ? "1" : "0"}`;
    return socialState?.sprites?.pokemon[key] ?? null;
  }

  function showToast(text: string, tone: "ok" | "error" | "reward" = "ok") {
    toast = { text, tone };
    setTimeout(() => {
      if (toast?.text === text) toast = null;
    }, 3600);
  }

  function formatClaimedSummary(payload: Record<string, unknown>): string {
    const claimed = Array.isArray(payload.claimed) ? payload.claimed : [];
    const rewards = Array.isArray(payload.rewards) ? payload.rewards : [];
    const count = claimed.length || rewards.length;
    if (count === 0) return "Rewards claimed!";
    let coins = 0;
    const items: string[] = [];
    for (const entry of claimed.length ? claimed.map((c: any) => c.reward ?? {}) : rewards) {
      if (typeof entry?.pokedollars === "number") coins += entry.pokedollars;
      if (typeof entry?.coins === "number") coins += entry.coins;
      if (typeof entry?.amount === "number" && (entry?.type === "pokedollars" || entry?.kind === "coins")) {
        coins += entry.amount;
      }
      if (typeof entry?.item === "string") items.push(entry.item);
      if (typeof entry?.item_name === "string") items.push(entry.item_name);
    }
    const parts: string[] = [];
    if (coins > 0) parts.push(`+${coins}¥`);
    if (items.length > 0) parts.push(items.slice(0, 2).join(", ") + (items.length > 2 ? ` +${items.length - 2}` : ""));
    return parts.length > 0
      ? `Opened ${count} gift${count === 1 ? "" : "s"}: ${parts.join(" · ")}`
      : `Claimed ${count} reward${count === 1 ? "" : "s"}!`;
  }

  const streakCount = $derived(
    socialState ? socialState.friends.filter((f) => f.flame_days > 0).length : 0
  );
  const giftableCount = $derived(
    socialState ? socialState.friends.filter((f) => !f.gift_sent_today).length : 0
  );

  const filteredFriends = $derived.by(() => {
    if (!socialState) return [];
    const q = query.trim().toLowerCase();
    return socialState.friends.filter((f) => {
      if (q) {
        const hay = `${f.display_name} ${f.tag_code} ${f.buddy_pokemon?.name ?? ""}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      if (activeTab === "streaks") return f.flame_days > 0;
      if (activeTab === "gifts") return !f.gift_sent_today;
      return true;
    });
  });

  const giftCap = $derived(socialState?.daily_gift_send_cap ?? 5);
  const giftsSent = $derived(socialState?.gifts_sent_today ?? 0);
  const giftCapReached = $derived(giftsSent >= giftCap);
  const giftPips = $derived(Array.from({ length: giftCap }, (_, i) => i < giftsSent));

  const unclaimedGiftCount = $derived(socialState?.unclaimed_gifts.length ?? 0);
  const unclaimedHyper = $derived(socialState?.unclaimed_hyper_rewards ?? 0);
  const unclaimedLucky = $derived(socialState?.unclaimed_lucky_rewards ?? 0);

  onMount(() => {
    const onState = (e: Event) => {
      socialState = (e as CustomEvent<SocialState>).detail;
      unregistered = false;
      unregisteredReason = null;
      offlineInfo = null;
      loading = false;
      refreshing = false;
      busy = false;
    };
    const onUnreg = (e: Event) => {
      const detail = (e as CustomEvent<{ reason?: string }>).detail;
      unregistered = true;
      unregisteredReason = detail?.reason ?? null;
      offlineInfo = null;
      loading = false;
      refreshing = false;
      busy = false;
    };
    const onOffline = (e: Event) => {
      offlineInfo = (e as CustomEvent<{ message: string; base_url?: string }>).detail;
      loading = false;
      refreshing = false;
      busy = false;
    };
    const onInvite = (e: Event) => {
      generatedInvite = (e as CustomEvent<InviteResponse>).detail;
      busy = false;
    };
    const onClaimed = (e: Event) => {
      const detail = (e as CustomEvent<Record<string, unknown>>).detail ?? {};
      showToast(formatClaimedSummary(detail), "reward");
      busy = false;
    };
    const onGiftSent = () => {
      showToast("Daily gift sent!", "ok");
      busy = false;
    };
    const onToast = (e: Event) => {
      const detail = (e as CustomEvent<{ message: string }>).detail;
      showToast(detail.message, "ok");
      busy = false;
    };
    const onError = (e: Event) => {
      const detail = (e as CustomEvent<{ message: string }>).detail;
      showToast(detail.message, "error");
      refreshing = false;
      busy = false;
    };

    window.addEventListener("social:state", onState);
    window.addEventListener("social:unregistered", onUnreg);
    window.addEventListener("social:offline", onOffline);
    window.addEventListener("social:invite", onInvite);
    window.addEventListener("social:claimed", onClaimed);
    window.addEventListener("social:gift_sent", onGiftSent);
    window.addEventListener("social:toast", onToast);
    window.addEventListener("social:error", onError);

    sendToAnki("ready");

    return () => {
      window.removeEventListener("social:state", onState);
      window.removeEventListener("social:unregistered", onUnreg);
      window.removeEventListener("social:offline", onOffline);
      window.removeEventListener("social:invite", onInvite);
      window.removeEventListener("social:claimed", onClaimed);
      window.removeEventListener("social:gift_sent", onGiftSent);
      window.removeEventListener("social:toast", onToast);
      window.removeEventListener("social:error", onError);
    };
  });

  function handleRefresh() {
    refreshing = true;
    sendToAnki("refresh");
  }

  function handleRegister() {
    const name = registerName.trim();
    if (name.length < 2 || busy) return;
    busy = true;
    sendToAnki("register", { display_name: name });
  }

  function handleSendGift(friend: FriendEntry) {
    if (friend.gift_sent_today || giftCapReached || busy) return;
    busy = true;
    sendToAnki("send_gift", { recipient_id: friend.user_id });
  }

  function handleRedeemInvite() {
    if (!inviteCodeInput.trim() || busy) return;
    busy = true;
    sendToAnki("redeem_invite", { invite_code: inviteCodeInput.trim() });
    inviteCodeInput = "";
    showAddModal = false;
  }

  function handleRemoveFriend(friendId: string) {
    if (confirmRemoveId !== friendId) {
      confirmRemoveId = friendId;
      return;
    }
    busy = true;
    confirmRemoveId = null;
    expandedId = null;
    sendToAnki("remove_friend", { friend_id: friendId });
  }

  function copyInvite(code: string) {
    navigator.clipboard?.writeText(code);
    showToast("Invite code copied", "ok");
  }

  function toggleExpand(friendId: string) {
    confirmRemoveId = null;
    expandedId = expandedId === friendId ? null : friendId;
  }
</script>

{#snippet iconUsers(cls = "h-4 w-4")}
  <svg class={cls} viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
    <path d="M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8Zm0 2c-3.86 0-7 2.02-7 4.5V19a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1v-1.5C16 15.02 12.86 13 9 13Zm7.5-2a3 3 0 1 0 0-6 3 3 0 0 0 0 6Zm.5 2c-.78 0-1.52.12-2.18.33 1.35.95 2.18 2.24 2.18 3.67V19a1 1 0 0 1-.12.48H21a1 1 0 0 0 1-1v-1c0-2.16-2.24-3.48-5-3.48Z" />
  </svg>
{/snippet}

{#snippet iconFlame(cls = "h-3.5 w-3.5")}
  <svg class={cls} viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
    <path d="M12.9 2.3c.3-.3.8-.1.8.3.1 2.2 1.2 3.8 2.6 5.3 1.8 1.9 3.7 3.9 3.7 7.1A8 8 0 0 1 4 15c0-3.3 2.1-6.1 4.1-8.2.4-.4 1-.1.9.4-.1 1 .1 2 .9 2.5.4-2.8 1.4-5.7 3-7.4ZM12 19a3.5 3.5 0 0 0 3.5-3.5c0-1.5-.8-2.6-1.7-3.6-.3-.3-.8-.1-.8.3 0 .9-.4 1.6-1 2-.5-.8-.7-1.7-.7-2.6 0-.4-.5-.6-.8-.3-1.2 1.2-2 2.6-2 4.2A3.5 3.5 0 0 0 12 19Z" />
  </svg>
{/snippet}

{#snippet iconGift(cls = "h-4 w-4")}
  <svg class={cls} viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <rect x="3.5" y="8" width="17" height="4" rx="1" />
    <path d="M5 12v7.5A1.5 1.5 0 0 0 6.5 21h11a1.5 1.5 0 0 0 1.5-1.5V12" />
    <path d="M12 8v13" />
    <path d="M12 8H8.5a2 2 0 1 1 0-4C10.8 4 12 8 12 8Z" />
    <path d="M12 8h3.5a2 2 0 1 0 0-4C13.2 4 12 8 12 8Z" />
  </svg>
{/snippet}

{#snippet iconCheck(cls = "h-3.5 w-3.5")}
  <svg class={cls} viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <path d="M5 13l4 4L19 7" />
  </svg>
{/snippet}

{#snippet iconSearch(cls = "h-3.5 w-3.5")}
  <svg class={cls} viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <circle cx="11" cy="11" r="7" />
    <path d="m20 20-3.5-3.5" />
  </svg>
{/snippet}

{#snippet iconSparkle(cls = "h-3 w-3")}
  <svg class={cls} viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
    <path d="M12 2l2.1 6.4L20.5 10.5l-6.4 2.1L12 19l-2.1-6.4L3.5 10.5l6.4-2.1L12 2Z" />
  </svg>
{/snippet}

<div class="flex h-full w-full flex-col border-r border-[var(--border-subtle)] bg-[var(--bg-panel)] text-[var(--text-main)]">
  <!-- Header -->
  <header class="flex items-center justify-between px-3.5 pt-3.5 pb-2.5">
    <div class="flex items-center gap-2">
      <span class="flex h-7 w-7 items-center justify-center rounded-lg bg-[var(--bg-pill)]/80 text-[var(--text-main)]">
        {@render iconUsers("h-4 w-4")}
      </span>
      <div>
        <div class="flex items-baseline gap-1.5">
          <h1 class="m-0 text-[14.5px] font-semibold leading-none tracking-[-0.015em]">Friends</h1>
          {#if socialState}
            <span class="text-[11.5px] font-medium text-[var(--text-muted)] tabular-nums">
              {socialState.friends.length}/50
            </span>
          {/if}
        </div>
        {#if socialState}
          <p class="mt-0.5 mb-0 font-mono text-[10.5px] text-[var(--text-muted)]">
            {socialState.display_name}#{socialState.tag_code}
          </p>
        {/if}
      </div>
    </div>

    <div class="flex items-center gap-1">
      {#if socialState}
        <button
          type="button"
          onclick={handleRefresh}
          title="Sync with server"
          class="flex h-7 w-7 cursor-pointer items-center justify-center rounded-lg border border-transparent text-[var(--text-muted)] transition-colors hover:border-[var(--border-subtle)] hover:bg-[var(--bg-card)] hover:text-[var(--text-main)]"
        >
          <svg
            class="h-3.5 w-3.5 {refreshing ? 'animate-spin' : ''}"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="2"
            stroke-linecap="round"
            stroke-linejoin="round"
          >
            <path d="M21 12a9 9 0 1 1-2.64-6.36" />
            <path d="M21 3v6h-6" />
          </svg>
        </button>
      {/if}
      <button
        type="button"
        onclick={() => sendToAnki("collapse")}
        title="Collapse sidebar"
        class="flex h-7 w-7 cursor-pointer items-center justify-center rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-card)] text-[var(--text-secondary)] shadow-[var(--shadow-card)] transition-colors hover:bg-[var(--bg-card-hover)]"
      >
        <svg class="h-3.5 w-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
          <path d="m14 18-6-6 6-6" />
        </svg>
      </button>
    </div>
  </header>

  <!-- Toast -->
  {#if toast}
    <div
      class="mx-3 mb-2 rounded-xl border px-3 py-2 text-[12px] font-medium leading-snug {toast.tone === 'error'
        ? 'border-red-500/30 bg-red-500/10 text-red-700 dark:text-red-300'
        : toast.tone === 'reward'
          ? 'border-[var(--accent-lucky)]/35 bg-[var(--accent-lucky-soft)] text-[var(--text-main)]'
          : 'border-[var(--accent-sage)]/30 bg-[var(--accent-sage-soft)] text-[var(--accent-sage)]'}"
    >
      {toast.text}
    </div>
  {/if}

  {#if loading}
    <div class="flex flex-1 flex-col items-center justify-center gap-2.5 px-4 text-xs text-[var(--text-muted)]">
      <div class="h-4 w-4 animate-spin rounded-full border-2 border-[var(--border-strong)] border-t-[var(--accent-flame)]"></div>
      <span>Connecting to Ankimon Friends…</span>
    </div>
  {:else if offlineInfo && !socialState}
    <!-- Clean Offline Recovery Card -->
    <div class="flex flex-1 flex-col justify-center px-3.5">
      <div class="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-card)] p-4 shadow-[var(--shadow-card)]">
        <h2 class="m-0 text-[13.5px] font-semibold">Backend Unreachable</h2>
        <p class="mt-1.5 mb-0 text-[12px] leading-relaxed text-[var(--text-secondary)]">
          {offlineInfo.message}
        </p>
        {#if offlineInfo.base_url}
          <p class="mt-2 mb-0 rounded-lg bg-[var(--bg-panel)] px-2.5 py-1.5 font-mono text-[10.5px] text-[var(--text-muted)]">
            {offlineInfo.base_url}
          </p>
        {/if}
        <button
          type="button"
          onclick={() => {
            loading = true;
            sendToAnki("ready");
          }}
          class="mt-3 w-full cursor-pointer rounded-lg bg-[var(--text-main)] py-2 text-[12px] font-semibold text-[var(--bg-card)] transition-opacity hover:opacity-90"
        >
          Retry Connection
        </button>
      </div>
    </div>
  {:else if unregistered}
    <!-- Zero-PII Trainer Onboarding -->
    <div class="flex flex-1 flex-col justify-center px-3.5">
      <div class="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-card)] p-4 shadow-[var(--shadow-card)]">
        <div class="flex items-center gap-2">
          <span class="flex h-7 w-7 items-center justify-center rounded-lg bg-[var(--accent-flame-soft)] text-[var(--accent-flame)]">
            {@render iconFlame("h-4 w-4")}
          </span>
          <div>
            <h2 class="m-0 text-[13.5px] font-semibold leading-tight">Join Ankimon Friends</h2>
            <p class="m-0 text-[11px] text-[var(--text-muted)]">Zero-PII · Local save only</p>
          </div>
        </div>

        {#if unregisteredReason}
          <p class="mt-2.5 mb-0 rounded-lg bg-amber-500/12 px-2.5 py-1.5 text-[11px] leading-snug text-amber-800 dark:text-amber-300">
            {unregisteredReason}
          </p>
        {:else}
          <p class="mt-2.5 mb-0 text-[12px] leading-relaxed text-[var(--text-secondary)]">
            Trade daily gifts, build study flames, and unlock Lucky Friends — no email or password needed.
          </p>
        {/if}

        <label for="register-name-input" class="mt-3 block text-[11px] font-medium text-[var(--text-muted)]">
          Trainer Display Name
        </label>
        <input
          id="register-name-input"
          bind:value={registerName}
          maxlength="24"
          placeholder="e.g. liwoe"
          onkeydown={(e) => e.key === "Enter" && handleRegister()}
          class="mt-1 w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-input)] px-2.5 py-2 text-[12.5px] text-[var(--text-main)] outline-none placeholder:text-[var(--text-muted)] focus:border-[var(--border-strong)]"
        />
        <button
          type="button"
          disabled={busy || registerName.trim().length < 2}
          onclick={handleRegister}
          class="mt-3 w-full cursor-pointer rounded-lg bg-[var(--text-main)] px-3 py-2 text-[12.5px] font-semibold text-[var(--bg-card)] transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-45"
        >
          {busy ? "Creating trainer profile…" : "Start Studying Together"}
        </button>
      </div>
    </div>
  {:else if socialState}
    <!-- Search + Add -->
    <div class="flex items-center gap-1.5 px-3 pb-2">
      <div class="relative flex min-w-0 flex-1 items-center">
        <span class="pointer-events-none absolute left-2.5 text-[var(--text-muted)]">
          {@render iconSearch("h-3.5 w-3.5")}
        </span>
        <input
          bind:value={query}
          type="text"
          placeholder="Search friends..."
          class="w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-input)] py-1.5 pr-7 pl-8 text-[12px] text-[var(--text-main)] outline-none placeholder:text-[var(--text-muted)] focus:border-[var(--border-strong)]"
        />
        {#if query}
          <button
            type="button"
            onclick={() => (query = "")}
            aria-label="Clear search"
            class="absolute right-2 cursor-pointer text-[11px] text-[var(--text-muted)] hover:text-[var(--text-main)]"
          >
            ✕
          </button>
        {/if}
      </div>
      <button
        type="button"
        onclick={() => {
          generatedInvite = null;
          showAddModal = true;
        }}
        class="shrink-0 cursor-pointer rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-card)] px-2.5 py-1.5 text-[12px] font-semibold text-[var(--text-main)] shadow-[var(--shadow-card)] transition-colors hover:bg-[var(--bg-card-hover)]"
      >
        + Add
      </button>
    </div>

    <!-- Segmented Filter Pills -->
    <div class="px-3 pb-2.5">
      <div class="grid grid-cols-3 gap-1 rounded-xl bg-[var(--bg-pill)]/65 p-1">
        <button
          type="button"
          onclick={() => (activeTab = "all")}
          class="cursor-pointer rounded-lg py-1 text-[11.5px] font-medium transition-all {activeTab === 'all'
            ? 'bg-[var(--bg-card)] text-[var(--text-main)] shadow-[var(--shadow-card)]'
            : 'text-[var(--text-secondary)] hover:text-[var(--text-main)]'}"
        >
          All
        </button>
        <button
          type="button"
          onclick={() => (activeTab = "streaks")}
          class="flex cursor-pointer items-center justify-center gap-1 rounded-lg py-1 text-[11.5px] font-medium transition-all {activeTab === 'streaks'
            ? 'bg-[var(--bg-card)] text-[var(--text-main)] shadow-[var(--shadow-card)]'
            : 'text-[var(--text-secondary)] hover:text-[var(--text-main)]'}"
        >
          <span class="text-[var(--accent-flame)]">{@render iconFlame("h-3 w-3")}</span>
          <span>{streakCount}</span>
        </button>
        <button
          type="button"
          onclick={() => (activeTab = "gifts")}
          class="flex cursor-pointer items-center justify-center gap-1 rounded-lg py-1 text-[11.5px] font-medium transition-all {activeTab === 'gifts'
            ? 'bg-[var(--bg-card)] text-[var(--text-main)] shadow-[var(--shadow-card)]'
            : 'text-[var(--text-secondary)] hover:text-[var(--text-main)]'}"
        >
          <span class="text-[var(--accent-flame)]">{@render iconGift("h-3.5 w-3.5")}</span>
          <span>{giftableCount}</span>
        </button>
      </div>
    </div>

    <!-- Pending Rewards Inbox -->
    {#if unclaimedGiftCount > 0 || unclaimedHyper > 0 || unclaimedLucky > 0}
      <div class="flex flex-col gap-1.5 px-3 pb-2.5">
        {#if unclaimedGiftCount > 0}
          <button
            type="button"
            disabled={busy}
            onclick={() => {
              busy = true;
              sendToAnki("claim_gifts");
            }}
            class="flex w-full cursor-pointer items-center justify-between rounded-xl border border-[var(--accent-flame)]/30 bg-[var(--accent-flame-soft)] px-3 py-2 text-[12px] font-semibold text-[var(--text-main)] transition-transform active:scale-[0.99] disabled:opacity-50"
          >
            <span class="flex items-center gap-2">
              <span class="text-[var(--accent-flame)]">{@render iconGift("h-4 w-4")}</span>
              <span>{unclaimedGiftCount} {unclaimedGiftCount === 1 ? "gift" : "gifts"} waiting</span>
            </span>
            <span class="rounded-md bg-[var(--accent-flame)] px-2 py-0.5 text-[11px] font-semibold text-white">
              Open
            </span>
          </button>
        {/if}

        {#if unclaimedHyper > 0}
          <button
            type="button"
            disabled={busy}
            onclick={() => {
              busy = true;
              sendToAnki("claim_hyper");
            }}
            class="flex w-full cursor-pointer items-center justify-between rounded-xl border border-[var(--accent-lucky)]/35 bg-[var(--accent-lucky-soft)] px-3 py-2 text-[12px] font-semibold text-[var(--text-main)] disabled:opacity-50"
          >
            <span class="flex items-center gap-1.5">
              <span class="text-[var(--accent-lucky)]">{@render iconSparkle("h-3.5 w-3.5")}</span>
              <span>Hyper Milestone</span>
            </span>
            <span class="rounded-md bg-[var(--accent-lucky)] px-2 py-0.5 text-[11px] text-white">Claim</span>
          </button>
        {/if}

        {#if unclaimedLucky > 0}
          <button
            type="button"
            disabled={busy}
            onclick={() => {
              busy = true;
              sendToAnki("claim_lucky");
            }}
            class="flex w-full cursor-pointer items-center justify-between rounded-xl border border-[var(--accent-lucky)]/45 bg-[var(--accent-lucky-soft)] px-3 py-2 text-[12px] font-semibold text-[var(--text-main)] disabled:opacity-50"
          >
            <span class="flex items-center gap-1.5">
              <span class="text-[var(--accent-lucky)]">{@render iconSparkle("h-3.5 w-3.5")}</span>
              <span>Lucky Friend Bonus</span>
            </span>
            <span class="rounded-md bg-[var(--accent-lucky)] px-2 py-0.5 text-[11px] text-white">Claim</span>
          </button>
        {/if}
      </div>
    {/if}

    <!-- Friend List -->
    <main class="friends-scroll flex-1 space-y-2 overflow-y-auto px-3 pb-3">
      {#if filteredFriends.length === 0}
        <div class="flex flex-col items-center justify-center rounded-2xl border border-dashed border-[var(--border-subtle)] px-4 py-9 text-center">
          <span class="mb-2 text-[var(--text-muted)]">{@render iconUsers("h-6 w-6")}</span>
          <p class="m-0 text-[12.5px] font-semibold text-[var(--text-secondary)]">
            {socialState.friends.length === 0 ? "Your party is empty" : "No friends match"}
          </p>
          <p class="mt-1 mb-0 text-[11.5px] leading-relaxed text-[var(--text-muted)]">
            {socialState.friends.length === 0
              ? "Invite a study buddy with a 24h code to start daily gift streaks."
              : "Try clearing your search or switching tabs."}
          </p>
          {#if socialState.friends.length === 0}
            <button
              type="button"
              onclick={() => {
                generatedInvite = null;
                showAddModal = true;
              }}
              class="mt-3 cursor-pointer rounded-lg bg-[var(--text-main)] px-3 py-1.5 text-[11.5px] font-semibold text-[var(--bg-card)] hover:opacity-90"
            >
              + Add Your First Friend
            </button>
          {/if}
        </div>
      {:else}
        {#each filteredFriends as friend (friend.user_id)}
          <div
            class="rounded-2xl border bg-[var(--bg-card)] shadow-[var(--shadow-card)] transition-all hover:bg-[var(--bg-card-hover)] hover:shadow-[var(--shadow-card-hover)] {friend.is_lucky_friend
              ? 'border-[var(--accent-lucky)]/60'
              : 'border-[var(--border-subtle)]'}"
          >
            <div class="flex items-center justify-between gap-2 px-2.5 py-2">
              <!-- Clickable left area toggles details drawer -->
              <button
                type="button"
                onclick={() => toggleExpand(friend.user_id)}
                class="flex min-w-0 flex-1 cursor-pointer items-center gap-2.5 border-0 bg-transparent p-0 text-left"
              >
                <!-- Trainer + Buddy Diorama -->
                <div class="relative flex h-12 w-[62px] shrink-0 items-end justify-center">
                  <div class="pointer-events-none absolute right-1 bottom-0.5 left-1 h-2 rounded-full bg-black/[0.06] dark:bg-black/35"></div>
                  {#if trainerSrc(friend)}
                    <img
                      src={trainerSrc(friend)}
                      alt={friend.display_name}
                      class="pixel-sprite relative z-10 h-11 w-auto max-w-[34px] object-contain object-bottom"
                    />
                  {:else}
                    <div class="relative z-10 flex h-9 w-9 items-center justify-center rounded-full border border-[var(--border-subtle)] bg-[var(--bg-pill)] text-[12px] font-semibold text-[var(--text-secondary)]">
                      {friend.display_name.slice(0, 1).toUpperCase()}
                    </div>
                  {/if}

                  {#if buddySrc(friend)}
                    <div class="relative z-20 -ml-2.5 flex items-end">
                      <img
                        src={buddySrc(friend)}
                        alt={friend.buddy_pokemon?.name ?? "Buddy"}
                        class="pixel-sprite h-9 w-9 object-contain object-bottom"
                      />
                      {#if friend.buddy_pokemon?.shiny}
                        <span title="Shiny Buddy" class="absolute -top-0.5 -right-0.5 text-[var(--accent-lucky)]">
                          {@render iconSparkle("h-2.5 w-2.5")}
                        </span>
                      {/if}
                    </div>
                  {/if}
                </div>

                <!-- Friend Metadata -->
                <div class="min-w-0 flex-1">
                  <div class="flex items-center gap-1.5">
                    <span class="truncate text-[13px] font-semibold leading-tight text-[var(--text-main)]">
                      {friend.display_name}
                    </span>
                    {#if friend.is_lucky_friend}
                      <span title="Lucky Friend" class="shrink-0 text-[var(--accent-lucky)]">
                        {@render iconSparkle("h-3 w-3")}
                      </span>
                    {/if}
                  </div>

                  <div class="mt-1 flex items-center gap-1.5">
                    <span
                      class="inline-block rounded-md px-1.5 py-[1px] text-[10px] font-semibold leading-tight {TIER_META[friend.friendship_tier]?.pill ?? ''}"
                    >
                      {TIER_META[friend.friendship_tier]?.short ?? "Friend"}
                    </span>
                    {#if friend.buddy_pokemon}
                      <span class="truncate text-[11px] text-[var(--text-muted)]">
                        {friend.buddy_pokemon.name} · L.{friend.buddy_pokemon.level}
                      </span>
                    {/if}
                  </div>
                </div>
              </button>

              <!-- Right: Flame Pill + Gift Action -->
              <div class="flex shrink-0 items-center gap-1.5">
                {#if friend.flame_days > 0}
                  <div
                    title={friend.flame_at_risk
                      ? "Streak at risk — exchange a gift before UTC midnight!"
                      : `${friend.flame_days}-day study streak`}
                    class="flex items-center gap-0.5 rounded-full px-1.5 py-0.5 text-[11.5px] font-semibold tabular-nums {friend.flame_at_risk
                      ? 'animate-pulse bg-[var(--accent-lucky-soft)] text-[var(--accent-lucky)]'
                      : 'bg-[var(--accent-flame-soft)] text-[var(--accent-flame)]'}"
                  >
                    {@render iconFlame("h-3 w-3")}
                    <span>{friend.flame_days}</span>
                  </div>
                {/if}

                {#if friend.gift_sent_today}
                  <span
                    title="Gift sent today"
                    class="flex h-7 w-7 items-center justify-center rounded-lg bg-[var(--accent-sage-soft)] text-[var(--accent-sage)]"
                  >
                    {@render iconCheck("h-3.5 w-3.5")}
                  </span>
                {:else}
                  <button
                    type="button"
                    disabled={giftCapReached || busy}
                    onclick={() => handleSendGift(friend)}
                    title={giftCapReached ? "Daily gift limit reached" : "Send daily gift"}
                    class="flex h-7 w-7 cursor-pointer items-center justify-center rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-input)] text-[var(--text-secondary)] transition-all hover:border-[var(--accent-flame)]/40 hover:bg-[var(--accent-flame-soft)] hover:text-[var(--accent-flame)] active:scale-95 disabled:cursor-not-allowed disabled:opacity-35"
                  >
                    {@render iconGift("h-4 w-4")}
                  </button>
                {/if}
              </div>
            </div>

            <!-- Expandable Details Drawer -->
            {#if expandedId === friend.user_id}
              <div class="border-t border-[var(--border-subtle)] px-3 py-2.5 text-[11px] text-[var(--text-muted)]">
                <div class="flex items-center justify-between">
                  <span class="font-mono text-[11px] text-[var(--text-secondary)]">
                    {friend.display_name}#{friend.tag_code}
                  </span>
                  <span class="tabular-nums font-medium">{friend.friendship_days}d total</span>
                </div>

                {#if TIER_META[friend.friendship_tier]?.nextAt}
                  <div class="mt-2">
                    <div class="h-1.5 w-full overflow-hidden rounded-full bg-[var(--bg-pill)]">
                      <div
                        class="h-full rounded-full bg-[var(--accent-flame)] transition-all"
                        style="width: {Math.min(100, Math.round((friend.friendship_days / (TIER_META[friend.friendship_tier].nextAt ?? 100)) * 100))}%"
                      ></div>
                    </div>
                    <div class="mt-1 flex justify-between text-[10.5px]">
                      <span>Next: {TIER_META[friend.friendship_tier].nextLabel}</span>
                      <span class="tabular-nums">
                        {friend.friendship_days}/{TIER_META[friend.friendship_tier].nextAt}d
                      </span>
                    </div>
                  </div>
                {:else}
                  <div class="mt-1.5 text-[10.5px] font-medium text-[var(--accent-lucky)]">
                    Max Tier · 5% daily Lucky Friend chance
                  </div>
                {/if}

                <div class="mt-2 flex justify-end">
                  <button
                    type="button"
                    onclick={() => handleRemoveFriend(friend.user_id)}
                    class="cursor-pointer rounded-md px-2 py-0.5 text-[11px] font-medium transition-colors {confirmRemoveId === friend.user_id
                      ? 'bg-red-600 text-white'
                      : 'text-[var(--text-muted)] hover:bg-red-500/10 hover:text-red-600'}"
                  >
                    {confirmRemoveId === friend.user_id ? "Click again to remove" : "Remove friend"}
                  </button>
                </div>
              </div>
            {/if}
          </div>
        {/each}
      {/if}
    </main>

    <!-- Sticky Footer with 5-Pip Daily Gift Tracker -->
    <footer class="flex items-center justify-between border-t border-[var(--border-subtle)] bg-[var(--bg-footer)] px-3 py-2.5 text-[11.5px]">
      <button
        type="button"
        onclick={() => {
          generatedInvite = null;
          showAddModal = true;
        }}
        class="cursor-pointer rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-card)] px-2.5 py-1 font-semibold text-[var(--text-main)] shadow-[var(--shadow-card)] transition-colors hover:bg-[var(--bg-card-hover)]"
      >
        + Add Friend
      </button>

      <div class="flex items-center gap-2" title="Daily gifts sent (resets at UTC midnight)">
        <div class="flex items-center gap-1">
          {#each giftPips as filled, idx (idx)}
            <span
              class="h-2 w-2 rounded-full transition-colors {filled
                ? 'bg-[var(--accent-flame)]'
                : 'bg-[var(--border-strong)]/70'}"
            ></span>
          {/each}
        </div>
        <span class="font-medium text-[var(--text-secondary)] tabular-nums">
          {giftsSent}/{giftCap}
        </span>
      </div>
    </footer>
  {/if}

  <!-- Add Friend Modal -->
  {#if showAddModal}
    <div class="fixed inset-0 z-50 flex items-center justify-center bg-black/35 p-3.5 backdrop-blur-[1px]">
      <div class="w-full max-w-[264px] rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-card)] p-4 shadow-xl">
        <div class="flex items-center justify-between">
          <h3 class="m-0 text-[14px] font-semibold">Add Friend</h3>
          <button
            type="button"
            onclick={() => (showAddModal = false)}
            aria-label="Close dialog"
            class="flex h-6 w-6 cursor-pointer items-center justify-center rounded-md text-[var(--text-muted)] hover:bg-[var(--bg-pill)] hover:text-[var(--text-main)]"
          >
            <svg class="h-3.5 w-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round">
              <path d="M18 6 6 18M6 6l12 12" />
            </svg>
          </button>
        </div>

        <div class="mt-3">
          <label for="redeem-invite-input" class="block text-[11.5px] font-medium text-[var(--text-secondary)]">
            Redeem an invite code
          </label>
          <div class="mt-1.5 flex gap-1.5">
            <input
              id="redeem-invite-input"
              bind:value={inviteCodeInput}
              placeholder="K7M9P2X4Q8"
              onkeydown={(e) => e.key === "Enter" && handleRedeemInvite()}
              class="min-w-0 flex-1 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-input)] px-2.5 py-1.5 font-mono text-[12px] uppercase text-[var(--text-main)] outline-none placeholder:text-[var(--text-muted)] focus:border-[var(--border-strong)]"
            />
            <button
              type="button"
              disabled={busy || !inviteCodeInput.trim()}
              onclick={handleRedeemInvite}
              class="cursor-pointer rounded-lg bg-[var(--text-main)] px-3 py-1.5 text-[12px] font-semibold text-[var(--bg-card)] hover:opacity-90 disabled:opacity-45"
            >
              Add
            </button>
          </div>
        </div>

        <div class="mt-4 border-t border-[var(--border-subtle)] pt-3">
          <p class="m-0 text-[11.5px] font-medium text-[var(--text-secondary)]">
            Share a 24h single-use code
          </p>
          {#if generatedInvite}
            <div class="mt-2 flex items-center justify-between rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-panel)] px-2.5 py-2 font-mono text-[12.5px] font-semibold tracking-wider">
              <span>{generatedInvite.invite_code}</span>
              <button
                type="button"
                onclick={() => copyInvite(generatedInvite!.invite_code)}
                class="cursor-pointer rounded-md bg-[var(--bg-card)] px-2 py-0.5 font-sans text-[11px] font-medium text-[var(--text-secondary)] hover:text-[var(--text-main)]"
              >
                Copy
              </button>
            </div>
          {:else}
            <button
              type="button"
              disabled={busy}
              onclick={() => {
                busy = true;
                sendToAnki("create_invite");
              }}
              class="mt-2 w-full cursor-pointer rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-panel)] py-1.5 text-[12px] font-medium text-[var(--text-main)] transition-colors hover:bg-[var(--bg-pill)]"
            >
              Generate Invite Code
            </button>
          {/if}
        </div>
      </div>
    </div>
  {/if}
</div>
