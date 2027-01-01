<script lang="ts">
  import { social } from "../lib/social.svelte";
  import PixelIcon from "./PixelIcon.svelte";

  interface Props {
    mode: "loading" | "offline" | "unregistered" | "empty";
  }

  let { mode }: Props = $props();
  let registerName = $state("");

  const hasAnyFriends = $derived((social.state?.friends.length ?? 0) > 0);
</script>

{#if mode === "loading"}
  <div class="flex flex-1 flex-col items-center justify-center gap-2.5 px-4 text-[12px] text-[var(--text-muted)]">
    <div class="h-4 w-4 animate-spin border-2 border-[var(--border-subtle)] border-t-[var(--accent-blue)]"></div>
    <span>Connecting to Ankimon Friends…</span>
  </div>

{:else if mode === "offline" && social.offlineInfo}
  <div class="flex flex-1 flex-col justify-center px-3">
    <div class="px-dialog p-3.5">
      <h2 class="m-0 text-[13px] font-bold">Backend Unreachable</h2>
      <p class="mt-1.5 mb-0 text-[12px] leading-relaxed text-[var(--text-secondary)]">
        {social.offlineInfo.message}
      </p>
      {#if social.offlineInfo.base_url}
        <p class="px-box mt-2 mb-0 bg-[var(--bg-panel)] px-2 py-1 font-mono text-[10.5px] text-[var(--text-muted)]">
          {social.offlineInfo.base_url}
        </p>
      {/if}
      <button
        type="button"
        onclick={() => social.retry()}
        class="px-box px-btn px-btn-primary mt-3 w-full py-1.5 text-[12px] font-semibold"
      >
        Retry Connection
      </button>
    </div>
  </div>

{:else if mode === "unregistered"}
  <div class="flex flex-1 flex-col justify-center px-3">
    <div class="px-dialog p-3.5">
      <div class="flex items-center gap-2">
        <span class="flex h-7 w-7 items-center justify-center bg-[var(--accent-blue-soft)] text-[var(--accent-blue)]">
          <PixelIcon name="flame" class="h-4 w-4 text-[var(--accent-flame)]" />
        </span>
        <div>
          <h2 class="m-0 text-[13.5px] font-bold leading-tight">Join Ankimon Friends</h2>
          <p class="m-0 text-[10.5px] text-[var(--text-muted)]">Zero-PII · Local save only</p>
        </div>
      </div>

      {#if social.unregisteredReason}
        <p class="mt-2.5 mb-0 bg-[var(--accent-lucky-soft)] px-2.5 py-1.5 text-[11px] leading-snug text-[var(--accent-lucky)]">
          {social.unregisteredReason}
        </p>
      {:else}
        <p class="mt-2.5 mb-0 text-[12px] leading-relaxed text-[var(--text-secondary)]">
          Trade daily gifts, build study flames, and unlock Lucky Friends — no email or password needed.
        </p>
      {/if}

      <label for="register-name-input" class="mt-3 block text-[11px] font-semibold text-[var(--accent-blue)]">
        Trainer Display Name
      </label>
      <input
        id="register-name-input"
        bind:value={registerName}
        maxlength="24"
        placeholder="e.g. liwoe"
        onkeydown={(e) => e.key === "Enter" && social.register(registerName)}
        class="px-box mt-1 w-full bg-[var(--bg-input)] px-2.5 py-1.5 text-[12.5px] text-[var(--text-main)] outline-none placeholder:text-[var(--text-muted)]"
      />
      <button
        type="button"
        disabled={social.busy || registerName.trim().length < 2}
        onclick={() => social.register(registerName)}
        class="px-box px-btn px-btn-primary mt-3 w-full py-2 text-[12px] font-semibold"
      >
        {social.busy ? "Creating trainer profile…" : "Start Studying Together"}
      </button>
    </div>
  </div>

{:else if mode === "empty"}
  <div class="px-dialog mt-1 px-3.5 py-5 text-center">
    <span class="mx-auto mb-2 flex h-7 w-7 items-center justify-center bg-[var(--bg-active)] text-[var(--accent-blue)]">
      <PixelIcon name="users" class="h-4 w-4" />
    </span>
    <p class="m-0 text-[12.5px] font-bold text-[var(--text-main)]">
      {hasAnyFriends ? "No friends match" : "Your party is empty"}
    </p>
    <p class="mt-1 mb-0 text-[11.5px] leading-relaxed text-[var(--text-secondary)]">
      {hasAnyFriends
        ? "Try clearing your search or switching tabs."
        : "Invite a study buddy with a 24h code to start daily gift streaks."}
    </p>
    {#if !hasAnyFriends}
      <button
        type="button"
        onclick={() => social.openAddModal()}
        class="px-box px-btn px-btn-primary mt-3 px-3 py-1.5 text-[11.5px] font-semibold"
      >
        + Add Your First Friend
      </button>
    {:else}
      <button
        type="button"
        onclick={() => {
          social.query = "";
          social.activeTab = "all";
        }}
        class="px-box px-btn mt-3 px-3 py-1 text-[11.5px] font-semibold"
      >
        Clear filters
      </button>
    {/if}
  </div>
{/if}
