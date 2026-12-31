import { isAnki, sendToAnki } from "./bridge";
import { formatClaimedSummary } from "./tiers";
import type {
  FilterTab,
  FriendEntry,
  InviteResponse,
  OfflineInfo,
  SocialState,
  ToastMessage,
  ToastTone,
} from "./types";

class SocialStore {
  state = $state<SocialState | null>(null);
  unregistered = $state(false);
  unregisteredReason = $state<string | null>(null);
  offlineInfo = $state<OfflineInfo | null>(null);

  loading = $state(true);
  refreshing = $state(false);
  busy = $state(false);

  query = $state("");
  activeTab = $state<FilterTab>("all");
  expandedId = $state<string | null>(null);
  confirmRemoveId = $state<string | null>(null);

  showAddModal = $state(false);
  generatedInvite = $state<InviteResponse | null>(null);
  toast = $state<ToastMessage | null>(null);

  private toastTimer: ReturnType<typeof setTimeout> | null = null;

  readonly streakCount = $derived(
    this.state ? this.state.friends.filter((f) => f.flame_days > 0).length : 0
  );

  readonly giftableCount = $derived(
    this.state ? this.state.friends.filter((f) => !f.gift_sent_today).length : 0
  );

  readonly filteredFriends = $derived.by(() => {
    if (!this.state) return [];
    const q = this.query.trim().toLowerCase();
    return this.state.friends.filter((f) => {
      if (q) {
        const hay = `${f.display_name} ${f.tag_code} ${f.buddy_pokemon?.name ?? ""}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      if (this.activeTab === "streaks") return f.flame_days > 0;
      if (this.activeTab === "gifts") return !f.gift_sent_today;
      return true;
    });
  });

  readonly giftCap = $derived(this.state?.daily_gift_send_cap ?? 5);
  readonly giftsSent = $derived(this.state?.gifts_sent_today ?? 0);
  readonly giftCapReached = $derived(this.giftsSent >= this.giftCap);
  readonly giftPips = $derived(
    Array.from({ length: this.giftCap }, (_, i) => i < this.giftsSent)
  );

  readonly unclaimedGiftCount = $derived(this.state?.unclaimed_gifts.length ?? 0);
  readonly unclaimedHyper = $derived(this.state?.unclaimed_hyper_rewards ?? 0);
  readonly unclaimedLucky = $derived(this.state?.unclaimed_lucky_rewards ?? 0);
  readonly hasInbox = $derived(
    this.unclaimedGiftCount > 0 || this.unclaimedHyper > 0 || this.unclaimedLucky > 0
  );

  mount(): () => void {
    const onState = (e: Event) => {
      this.state = (e as CustomEvent<SocialState>).detail;
      this.unregistered = false;
      this.unregisteredReason = null;
      this.offlineInfo = null;
      this.loading = false;
      this.refreshing = false;
      this.busy = false;
    };

    const onUnreg = (e: Event) => {
      const detail = (e as CustomEvent<{ reason?: string }>).detail;
      this.unregistered = true;
      this.unregisteredReason = detail?.reason ?? null;
      this.offlineInfo = null;
      this.loading = false;
      this.refreshing = false;
      this.busy = false;
    };

    const onOffline = (e: Event) => {
      this.offlineInfo = (e as CustomEvent<OfflineInfo>).detail;
      this.loading = false;
      this.refreshing = false;
      this.busy = false;
    };

    const onInvite = (e: Event) => {
      this.generatedInvite = (e as CustomEvent<InviteResponse>).detail;
      this.busy = false;
    };

    const onClaimed = (e: Event) => {
      const detail = (e as CustomEvent<Record<string, unknown>>).detail ?? {};
      this.notify(formatClaimedSummary(detail), "reward");
      this.busy = false;
    };

    const onGiftSent = () => {
      this.notify("Daily gift sent!", "ok");
      this.busy = false;
    };

    const onToast = (e: Event) => {
      const detail = (e as CustomEvent<{ message: string }>).detail;
      this.notify(detail.message, "ok");
      this.busy = false;
    };

    const onError = (e: Event) => {
      const detail = (e as CustomEvent<{ message: string }>).detail;
      this.notify(detail.message, "error");
      this.refreshing = false;
      this.busy = false;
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
  }

  notify(text: string, tone: ToastTone = "ok"): void {
    this.toast = { text, tone };
    if (this.toastTimer) clearTimeout(this.toastTimer);
    this.toastTimer = setTimeout(() => {
      if (this.toast?.text === text) this.toast = null;
    }, 3400);
  }

  retry(): void {
    this.loading = true;
    sendToAnki("ready");
  }

  refresh(): void {
    if (this.refreshing) return;
    this.refreshing = true;
    sendToAnki("refresh");
  }

  collapse(): void {
    sendToAnki("collapse");
  }

  register(displayName: string): void {
    const clean = displayName.trim();
    if (clean.length < 2 || this.busy) return;
    this.busy = true;
    sendToAnki("register", { display_name: clean });
  }

  sendGift(friend: FriendEntry): void {
    if (friend.gift_sent_today || this.giftCapReached || this.busy) return;
    this.busy = true;
    sendToAnki("send_gift", { recipient_id: friend.user_id });
  }

  claim(kind: "claim_gifts" | "claim_hyper" | "claim_lucky"): void {
    if (this.busy) return;
    this.busy = true;
    sendToAnki(kind);
  }

  openAddModal(): void {
    this.generatedInvite = null;
    this.showAddModal = true;
  }

  closeAddModal(): void {
    this.showAddModal = false;
  }

  createInvite(): void {
    if (this.busy) return;
    this.busy = true;
    sendToAnki("create_invite");
  }

  redeemInvite(code: string): void {
    const clean = code.trim();
    if (!clean || this.busy) return;
    this.busy = true;
    sendToAnki("redeem_invite", { invite_code: clean });
    this.showAddModal = false;
  }

  toggleExpand(friendId: string): void {
    this.confirmRemoveId = null;
    this.expandedId = this.expandedId === friendId ? null : friendId;
  }

  requestRemove(friendId: string): void {
    if (this.confirmRemoveId !== friendId) {
      this.confirmRemoveId = friendId;
      return;
    }
    this.busy = true;
    this.confirmRemoveId = null;
    this.expandedId = null;
    sendToAnki("remove_friend", { friend_id: friendId });
  }

  copyText(text: string, label = "Copied"): void {
    if (!text) return;
    if (isAnki()) {
      sendToAnki("copy", { text, label });
      return;
    }
    if (navigator.clipboard?.writeText) {
      navigator.clipboard
        .writeText(text)
        .then(() => this.notify(label, "ok"))
        .catch(() => this.notify("Could not copy to clipboard", "error"));
    } else {
      this.notify("Clipboard unavailable", "error");
    }
  }
}

export const social = new SocialStore();
