<script lang="ts">
  import { social } from "../lib/social.svelte";
  import type { FilterTab } from "../lib/types";
  import PixelIcon from "./PixelIcon.svelte";

  interface Props {
    searchEl?: HTMLInputElement | null;
  }

  let { searchEl = $bindable(null) }: Props = $props();

  const tabs: { id: FilterTab; label: string }[] = [
    { id: "all", label: "All" },
    { id: "streaks", label: "Streaks" },
    { id: "gifts", label: "Gifts" },
  ];

  function tabCount(id: FilterTab): number | null {
    if (id === "streaks") return social.streakCount;
    if (id === "gifts") return social.giftableCount;
    return null;
  }
</script>

<div class="px-3 pt-2.5">
  <!-- Search + Add -->
  <div class="flex items-center gap-1.5">
    <div class="px-box relative flex min-w-0 flex-1 items-center bg-[var(--bg-input)] focus-within:border-[var(--accent-blue)]">
      <span class="pointer-events-none pl-2 text-[var(--text-muted)]">
        <PixelIcon name="search" class="h-3.5 w-3.5" />
      </span>
      <input
        bind:this={searchEl}
        bind:value={social.query}
        type="text"
        placeholder="Search friends"
        class="w-full border-0 bg-transparent py-1.5 pr-7 pl-1.5 text-[12px] text-[var(--text-main)] outline-none placeholder:text-[var(--text-muted)]"
      />
      {#if social.query}
        <button
          type="button"
          onclick={() => {
            social.query = "";
            searchEl?.focus();
          }}
          aria-label="Clear search"
          class="absolute right-1.5 flex h-5 w-5 cursor-pointer items-center justify-center border-0 bg-transparent text-[var(--text-muted)] hover:text-[var(--text-main)]"
        >
          <PixelIcon name="close" class="h-3 w-3" />
        </button>
      {:else}
        <kbd
          aria-hidden="true"
          class="pointer-events-none absolute right-1.5 border border-[var(--border-subtle)] bg-[var(--bg-card)] px-1 font-mono text-[10px] leading-[15px] text-[var(--text-muted)]"
        >
          /
        </kbd>
      {/if}
    </div>

    <button
      type="button"
      onclick={() => social.openAddModal()}
      class="px-box px-btn shrink-0 px-2.5 py-1.5 text-[12px] font-semibold"
    >
      + Add
    </button>
  </div>

  <!-- Ankidex-style Blue Underline Tabs -->
  <nav aria-label="Filter friends" class="mt-2.5 flex items-center gap-4 border-b border-[var(--border-subtle)]">
    {#each tabs as tab (tab.id)}
      <button
        type="button"
        aria-current={social.activeTab === tab.id ? "page" : undefined}
        onclick={() => (social.activeTab = tab.id)}
        class="relative -mb-px flex cursor-pointer items-center gap-1 border-0 border-b-2 bg-transparent pb-1.5 text-[12px] font-medium transition-colors {social.activeTab === tab.id
          ? 'border-[var(--accent-blue)] font-semibold text-[var(--accent-blue)]'
          : 'border-transparent text-[var(--text-secondary)] hover:text-[var(--text-main)]'}"
      >
        {#if tab.id === "streaks"}
          <PixelIcon
            name="flame"
            class="h-3 w-3 {social.activeTab === tab.id ? 'text-[var(--accent-flame)]' : 'text-[var(--text-muted)]'}"
          />
        {:else if tab.id === "gifts"}
          <PixelIcon
            name="gift"
            class="h-3 w-3 {social.activeTab === tab.id ? 'text-[var(--accent-blue)]' : 'text-[var(--text-muted)]'}"
          />
        {/if}
        <span>{tab.label}</span>
        {#if tabCount(tab.id) !== null}
          <span class="text-[10.5px] text-[var(--text-muted)] tabular-nums">{tabCount(tab.id)}</span>
        {/if}
      </button>
    {/each}
  </nav>
</div>
