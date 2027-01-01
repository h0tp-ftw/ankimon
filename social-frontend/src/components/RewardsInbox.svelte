<script lang="ts">
  import { social } from "../lib/social.svelte";
  import PixelIcon from "./PixelIcon.svelte";
</script>

{#if social.hasInbox}
  <div class="flex flex-col gap-1.5 px-3 pt-2.5">
    {#if social.unclaimedGiftCount > 0}
      <button
        type="button"
        disabled={social.busy}
        onclick={() => social.claim("claim_gifts")}
        class="px-box px-box-flame flex w-full cursor-pointer items-center justify-between bg-[var(--accent-flame-soft)] px-2.5 py-1.5 text-left text-[12px] font-semibold text-[var(--text-main)] transition-transform active:translate-y-px disabled:opacity-50"
      >
        <span class="flex items-center gap-2">
          <span class="text-[var(--accent-flame)]">
            <PixelIcon name="gift" class="h-3.5 w-3.5" />
          </span>
          <span>
            {social.unclaimedGiftCount}
            {social.unclaimedGiftCount === 1 ? "gift" : "gifts"} waiting
          </span>
        </span>
        <span class="bg-[var(--accent-flame)] px-1.5 py-0.5 text-[10.5px] font-bold text-white">
          Open
        </span>
      </button>
    {/if}

    {#if social.unclaimedHyper > 0}
      <button
        type="button"
        disabled={social.busy}
        onclick={() => social.claim("claim_hyper")}
        class="px-box px-box-lucky flex w-full cursor-pointer items-center justify-between bg-[var(--accent-lucky-soft)] px-2.5 py-1.5 text-left text-[12px] font-semibold text-[var(--text-main)] disabled:opacity-50"
      >
        <span class="flex items-center gap-1.5">
          <span class="text-[var(--accent-lucky)]">
            <PixelIcon name="sparkle" class="h-3.5 w-3.5" />
          </span>
          <span>Hyper Milestone</span>
        </span>
        <span class="bg-[var(--accent-lucky)] px-1.5 py-0.5 text-[10.5px] font-bold text-white">
          Claim
        </span>
      </button>
    {/if}

    {#if social.unclaimedLucky > 0}
      <button
        type="button"
        disabled={social.busy}
        onclick={() => social.claim("claim_lucky")}
        class="px-box px-box-lucky flex w-full cursor-pointer items-center justify-between bg-[var(--accent-lucky-soft)] px-2.5 py-1.5 text-left text-[12px] font-semibold text-[var(--text-main)] disabled:opacity-50"
      >
        <span class="flex items-center gap-1.5">
          <span class="text-[var(--accent-lucky)]">
            <PixelIcon name="sparkle" class="h-3.5 w-3.5" />
          </span>
          <span>Lucky Friend Bonus</span>
        </span>
        <span class="bg-[var(--accent-lucky)] px-1.5 py-0.5 text-[10.5px] font-bold text-white">
          Claim
        </span>
      </button>
    {/if}
  </div>
{/if}
