<script lang="ts">
  import { social } from "../lib/social.svelte";
  import PixelIcon from "./PixelIcon.svelte";

  let codeInput = $state("");

  function submitRedeem() {
    if (!codeInput.trim() || social.busy) return;
    social.redeemInvite(codeInput);
    codeInput = "";
  }
</script>

{#if social.showAddModal}
  <!-- svelte-ignore a11y_click_events_have_key_events -->
  <!-- svelte-ignore a11y_no_static_element_interactions -->
  <div
    onclick={(e) => e.target === e.currentTarget && social.closeAddModal()}
    class="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-3"
  >
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="add-friend-title"
      class="px-dialog w-full max-w-[262px] p-4 shadow-xl"
    >
      <div class="flex items-center justify-between">
        <h2 id="add-friend-title" class="m-0 text-[14px] font-bold">Add Friend</h2>
        <button
          type="button"
          onclick={() => social.closeAddModal()}
          aria-label="Close dialog"
          class="px-box px-btn h-6 w-6 text-[var(--text-muted)]"
        >
          <PixelIcon name="close" class="h-3 w-3" />
        </button>
      </div>

      <!-- Redeem code -->
      <div class="mt-3">
        <label
          for="redeem-invite-input"
          class="block text-[11px] font-semibold text-[var(--accent-blue)]"
        >
          Redeem invite code
        </label>
        <div class="mt-1.5 flex gap-1.5">
          <input
            id="redeem-invite-input"
            bind:value={codeInput}
            placeholder="K7M9P2X4Q8"
            onkeydown={(e) => e.key === "Enter" && submitRedeem()}
            class="px-box min-w-0 flex-1 bg-[var(--bg-input)] px-2 py-1.5 font-mono text-[12px] uppercase text-[var(--text-main)] outline-none placeholder:text-[var(--text-muted)]"
          />
          <button
            type="button"
            disabled={social.busy || !codeInput.trim()}
            onclick={submitRedeem}
            class="px-box px-btn px-btn-primary px-3 py-1.5 text-[12px] font-semibold"
          >
            Add
          </button>
        </div>
      </div>

      <!-- Generate invite -->
      <div class="mt-4 border-t border-[var(--border-subtle)] pt-3">
        <p class="m-0 text-[11px] font-semibold text-[var(--accent-blue)]">
          Share 24h single-use code
        </p>

        {#if social.generatedInvite}
          <div class="px-box mt-2 flex items-center justify-between bg-[var(--bg-panel)] px-2.5 py-1.5 font-mono text-[12.5px] font-bold tracking-wider">
            <span>{social.generatedInvite.invite_code}</span>
            <button
              type="button"
              onclick={() =>
                social.copyText(social.generatedInvite!.invite_code, "Invite code copied")}
              class="px-box px-btn px-2 py-0.5 font-sans text-[11px] font-semibold"
            >
              Copy
            </button>
          </div>
        {:else}
          <button
            type="button"
            disabled={social.busy}
            onclick={() => social.createInvite()}
            class="px-box px-btn mt-2 w-full py-1.5 text-[12px] font-semibold"
          >
            {social.busy ? "Generating…" : "Generate Invite Code"}
          </button>
        {/if}
      </div>
    </div>
  </div>
{/if}
