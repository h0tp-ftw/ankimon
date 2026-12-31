<script lang="ts">
  export type IconName =
    | "users"
    | "flame"
    | "gift"
    | "check"
    | "search"
    | "sparkle"
    | "refresh"
    | "collapse"
    | "close"
    | "chevron"
    | "copy";

  interface Props {
    name: IconName;
    class?: string;
  }

  let { name, class: cls = "h-3.5 w-3.5" }: Props = $props();
</script>

{#if name === "users"}
  <svg class={cls} viewBox="0 0 16 16" fill="currentColor" shape-rendering="crispEdges" aria-hidden="true">
    <path d="M4 2h4v4H4zM2 7h8v2h1v4H1V9h1zm9-4h3v3h-3zm0 4h3v1h1v4h-3V9h-1z" />
  </svg>
{:else if name === "flame"}
  <svg class={cls} viewBox="0 0 16 16" fill="currentColor" shape-rendering="crispEdges" aria-hidden="true">
    <path d="M8 1h1v2h1v2h2v2h1v4h-1v2h-2v1H6v-1H4v-2H3V7h1V5h1v2h1V4h1V2h1zm-1 9v2h2v-2H8V8H7z" />
  </svg>
{:else if name === "gift"}
  <svg class={cls} viewBox="0 0 16 16" fill="currentColor" shape-rendering="crispEdges" aria-hidden="true">
    <path d="M4 2h3v2h2V2h3v2h2v4h-1v6H3V8H2V4h2zm1 1v1h2V3zm4 0v1h2V3zM3 5v2h4V5zm6 0v2h4V5zM4 8v5h3V8zm5 0v5h3V8z" />
  </svg>
{:else if name === "check"}
  <svg class={cls} viewBox="0 0 16 16" fill="currentColor" shape-rendering="crispEdges" aria-hidden="true">
    <path d="M13 3h2v2h-1v1h-1v1h-1v1h-1v1h-1v1H9v1H8v1H6v-1H5v-1H4V9H3V8H2V6h2v1h1v1h1v1h2V8h1V7h1V6h1V5h1V4h1z" />
  </svg>
{:else if name === "search"}
  <svg class={cls} viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true">
    <circle cx="7" cy="7" r="4.5" />
    <path d="M10.5 10.5L14 14" stroke-linecap="square" />
  </svg>
{:else if name === "sparkle"}
  <svg class={cls} viewBox="0 0 16 16" fill="currentColor" shape-rendering="crispEdges" aria-hidden="true">
    <path d="M7 1h2v4h1v1h1v1h4v2h-4v1h-1v1H9v4H7v-4H6v-1H5V9H1V7h4V6h1V5h1z" />
  </svg>
{:else if name === "refresh"}
  <svg class={cls} viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="square" aria-hidden="true">
    <path d="M13 8a5 5 0 1 1-1.5-3.5" />
    <path d="M13 2.5v3h-3" />
  </svg>
{:else if name === "collapse"}
  <svg class={cls} viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="square" aria-hidden="true">
    <path d="M10 3.5L5.5 8 10 12.5" />
  </svg>
{:else if name === "close"}
  <svg class={cls} viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="square" aria-hidden="true">
    <path d="M4 4l8 8M12 4l-8 8" />
  </svg>
{:else if name === "chevron"}
  <svg class={cls} viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="square" aria-hidden="true">
    <path d="M4 6l4 4 4-4" />
  </svg>
{:else if name === "copy"}
  <svg class={cls} viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="square" aria-hidden="true">
    <rect x="5" y="5" width="8" height="8" />
    <path d="M3 11V3h8" />
  </svg>
{/if}
