<script lang="ts">
  // HOLY SHIT I LOVE SVELTE AND TAILWINDCSS SO MUCH IT IS SO MUCH BETTER

  import { onMount } from "svelte";
  import AddFriendModal from "./components/AddFriendModal.svelte";
  import FilterBar from "./components/FilterBar.svelte";
  import FriendCard from "./components/FriendCard.svelte";
  import RewardsInbox from "./components/RewardsInbox.svelte";
  import SidebarFooter from "./components/SidebarFooter.svelte";
  import SidebarHeader from "./components/SidebarHeader.svelte";
  import StatePanel from "./components/StatePanel.svelte";
  import ToastBanner from "./components/ToastBanner.svelte";
  import { social } from "./lib/social.svelte";

  let searchEl = $state<HTMLInputElement | null>(null);

  onMount(() => {
    const unmountStore = social.mount();

    // Match pc.js gold focus frame: hidden on mouse clicks, visible on Tab/Arrows
    const setMouse = () => document.documentElement.setAttribute("data-mouse", "");
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      if (e.key === "Tab" || e.key.startsWith("Arrow")) {
        document.documentElement.removeAttribute("data-mouse");
      }

      const inInput = document.activeElement?.matches("input, textarea");

      if (e.key === "/" && !inInput && !social.showAddModal && searchEl) {
        e.preventDefault();
        searchEl.focus();
        searchEl.select();
      } else if (e.key === "Escape") {
        if (social.showAddModal) social.closeAddModal();
        else if (social.query) social.query = "";
        else if (social.expandedId) social.expandedId = null;
      }
    };

    setMouse();
    window.addEventListener("mousedown", setMouse, true);
    window.addEventListener("keydown", onKeyDown);

    return () => {
      unmountStore();
      window.removeEventListener("mousedown", setMouse, true);
      window.removeEventListener("keydown", onKeyDown);
    };
  });
</script>

<div class="flex h-full w-full flex-col border-r border-[var(--border-subtle)] bg-[var(--bg-panel)] text-[var(--text-main)]">
  <SidebarHeader />
  <ToastBanner />

  {#if social.loading}
    <StatePanel mode="loading" />
  {:else if social.offlineInfo && !social.state}
    <StatePanel mode="offline" />
  {:else if social.unregistered}
    <StatePanel mode="unregistered" />
  {:else if social.state}
    <FilterBar bind:searchEl />
    <RewardsInbox />

    <main class="friends-scroll flex-1 space-y-2 overflow-y-auto px-3 py-2.5">
      {#if social.filteredFriends.length === 0}
        <StatePanel mode="empty" />
      {:else}
        {#each social.filteredFriends as friend (friend.user_id)}
          <FriendCard {friend} />
        {/each}
      {/if}
    </main>

    <SidebarFooter />
  {/if}

  <AddFriendModal />
</div>
