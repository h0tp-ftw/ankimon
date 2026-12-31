<script lang="ts">
  import { social } from "../lib/social.svelte";

  const toneStyle = $derived(
    social.toast?.tone === "error"
      ? "bg-[var(--accent-danger-soft)] text-[var(--accent-danger)]"
      : social.toast?.tone === "reward"
        ? "px-box-lucky bg-[var(--accent-lucky-soft)] text-[var(--text-main)]"
        : "bg-[var(--accent-sage-soft)] text-[var(--accent-sage)]"
  );
</script>

{#if social.toast}
  <div role="status" class="px-3 pt-2">
    <div class="px-box {toneStyle} px-2.5 py-1.5 text-[11.5px] font-semibold leading-snug">
      {social.toast.text}
    </div>
  </div>
{/if}
