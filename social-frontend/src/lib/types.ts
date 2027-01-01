export type FriendshipTier = "good" | "great" | "ultra" | "hyper";
export type FilterTab = "all" | "streaks" | "gifts";
export type ToastTone = "ok" | "error" | "reward";

export interface BuddyPokemon {
  species_id: number;
  name: string;
  shiny: boolean;
  level: number;
}

export interface FriendEntry {
  user_id: string;
  display_name: string;
  tag_code: string;
  trainer_sprite?: string | null;
  buddy_pokemon?: BuddyPokemon | null;
  streak_days: number;
  friendship_days: number;
  friendship_tier: FriendshipTier;
  flame_days: number;
  flame_at_risk: boolean;
  is_hyper_friend: boolean;
  is_lucky_friend: boolean;
  gift_sent_today: boolean;
}

export interface UnclaimedGift {
  gift_id: string;
  sender_id: string;
  utc_day: string;
  created_at: string;
  streak_expires_at: string;
}

export interface InviteResponse {
  invite_code: string;
  expires_at: string;
}

export interface SpriteMap {
  trainers: Record<string, string>;
  pokemon: Record<string, string>;
  items?: Record<string, string>;
  badges?: Record<string, string>;
}

export interface SocialState {
  user_id: string;
  display_name: string;
  tag_code: string;
  state_version: number;
  gifts_sent_today: number;
  daily_gift_send_cap: number;
  friends: FriendEntry[];
  unclaimed_gifts: UnclaimedGift[];
  unclaimed_hyper_rewards: number;
  unclaimed_lucky_rewards?: number;
  sprites?: SpriteMap;
  /** Optional base URL pointing to src/Ankimon/ankimon_sprites for static asset fallback */
  sprite_base_url?: string;
}

export interface OfflineInfo {
  message: string;
  base_url?: string;
}

export interface ToastMessage {
  text: string;
  tone: ToastTone;
}
