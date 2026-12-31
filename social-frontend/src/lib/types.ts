export type FriendshipTier = "good" | "great" | "ultra" | "hyper";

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
}

export interface InviteResponse {
  invite_code: string;
  expires_at: string;
}

export interface SpriteMap {
  trainers: Record<string, string>;
  pokemon: Record<string, string>;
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
}
