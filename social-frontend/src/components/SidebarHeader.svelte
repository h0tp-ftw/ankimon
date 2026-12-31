<script lang="ts">
  import { social } from "../lib/social.svelte";
  import { resolveItemSprite } from "../lib/sprites";
  import PixelIcon from "./PixelIcon.svelte";

  let spriteFailed = $state(false);
  const headerSprite = $derived(resolveItemSprite(social.state, "friend-ball"));
</script>

<header class="flex items-center justify-between border-b border-[var(--border-subtle)] px-3 pt-3 pb-2.5">
  <div class="flex min-w-0 items-center gap-2">
    <div class="flex h-7 w-7 shrink-0 items-center justify-center">
      {#if headerSprite && !spriteFailed}
        <img
          src={headerSprite}
          alt=""
          onerror={() => (spriteFailed = true)}
          class="pixel-sprite h-6 w-6 object-contain"
        />
      {:else}
        <span class="px-box flex h-7 w-7 items-center justify-center bg-[var(--bg-active)] text-[var(--accent-blue)]">
          <PixelIcon name="users" class="h-3.5 w-3.5" />
        </span>
      {/if}
    </div>

    <div class="min-w-0">
      <div class="flex items-baseline gap-1.5">
        <h1 class="m-0 text-[14.5px] font-bold leading-none tracking-[-0.015em]">Friends</h1>
        {#if social.state}
          <span class="text-[11px] font-medium text-[var(--text-muted)] tabular-nums">
            {social.state.friends.length}/50
          </span>
        {/if}
      </div>
      {#if social.state}
        <button
          type="button"
          onclick={() =>
            social.copyText(
              `${social.state!.display_name}#${social.state!.tag_code}`,
              "Trainer tag copied"
            )}
          title="Click to copy your trainer tag"
          class="mt-0.5 block max-w-full cursor-pointer truncate border-0 bg-transparent p-0 font-mono text-[10.5px] text-[var(--text-muted)] transition-colors hover:text-[var(--accent-blue)]"
        >
          {social.state.display_name}#{social.state.tag_code}
        </button>
      {/if}
    </div>
  </div>

  <div class="flex shrink-0 items-center gap-1">
    {#if social.state}
      <button
        type="button"
        onclick={() => social.refresh()}
        title="Sync with server"
        aria-label="Sync with server"
        class="px-box px-btn h-7 w-7 text-[var(--text-secondary)]"
      >
        <PixelIcon
          name="refresh"
          class="h-3.5 w-3.5 {social.refreshing ? 'animate-spin text-[var(--accent-blue)]' : ''}"
        />
      </button>
    {/if}

    <button
      type="button"
      onclick={() => social.collapse()}
      title="Collapse sidebar"
      aria-label="Collapse sidebar"
      class="px-box px-btn h-7 w-7 text-[var(--text-secondary)]"
    >
      <PixelIcon name="collapse" class="h-3.5 w-3.5" />
    </button>
  </div>
</header>
