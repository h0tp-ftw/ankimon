import type { FriendEntry, SocialState } from "./types";

function joinBase(base: string | undefined, relPath: string): string | null {
  if (!base) return null;
  return `${base.replace(/\/+$/, "")}/${relPath.replace(/^\/+/, "")}`;
}

export function resolveTrainerSprite(
  state: SocialState | null,
  friend: FriendEntry
): string | null {
  const key = (friend.trainer_sprite || "acetrainer-gen3").replace(/\.png$/i, "");
  return (
    state?.sprites?.trainers[key] ??
    state?.sprites?.trainers["acetrainer-gen3"] ??
    joinBase(state?.sprite_base_url, `trainers/${key}.png`)
  );
}

export function resolveBuddySprite(
  state: SocialState | null,
  friend: FriendEntry
): string | null {
  const b = friend.buddy_pokemon;
  if (!b) return null;
  const key = `${b.species_id}:${b.shiny ? "1" : "0"}`;
  const folder = b.shiny ? "pokemon/front_shiny" : "pokemon/front_default";
  return (
    state?.sprites?.pokemon[key] ??
    joinBase(state?.sprite_base_url, `${folder}/${b.species_id}.png`)
  );
}

export function resolveItemSprite(
  state: SocialState | null,
  itemKey: string
): string | null {
  const clean = itemKey.replace(/\.png$/i, "");
  return (
    state?.sprites?.items?.[clean] ??
    joinBase(state?.sprite_base_url, `items/${clean}.png`)
  );
}
