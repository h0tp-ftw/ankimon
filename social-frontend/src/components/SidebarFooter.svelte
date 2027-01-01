<script lang="ts">
  import { social } from "../lib/social.svelte";
</script>

<footer class="flex items-center justify-between border-t border-[var(--border-subtle)] bg-[var(--bg-footer)] px-3 py-2.5 text-[11.5px]">
  <button
    type="button"
    onclick={() => social.openAddModal()}
    class="px-box px-btn px-2.5 py-1 text-[11.5px] font-semibold"
  >
    + Add Friend
  </button>

  <div class="flex items-center gap-2" title="Daily gifts sent (resets at UTC midnight)">
    <div class="flex items-center gap-1">
      {#each social.giftPips as filled, idx (idx)}
        <span
          class="h-2 w-2 transition-colors {filled
            ? 'bg-[var(--accent-blue)]'
            : 'bg-[var(--border-strong)]/60'}"
        ></span>
      {/each}
    </div>
    <span class="font-semibold text-[var(--text-secondary)] tabular-nums">
      {social.giftsSent}/{social.giftCap}
    </span>
  </div>
</footer>
