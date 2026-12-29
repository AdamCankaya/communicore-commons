import { Status } from "./models";

export type AnimationStatus = Exclude<Status, "stale">;
export type AvatarEffect = AnimationStatus;

export interface AnimationDefinition {
  effect: AvatarEffect;
  once: boolean;
}

export type AnimationPreset = Partial<Record<AnimationStatus, AnimationDefinition>>;

const defaultPreset: Record<AnimationStatus, AnimationDefinition> = {
  idle: { effect: "idle", once: false },
  thinking: { effect: "thinking", once: false },
  tool: { effect: "tool", once: false },
  done: { effect: "done", once: true },
  error: { effect: "error", once: true },
};

/**
 * Named, registered definitions make it possible to add presets without
 * coupling status interpretation to the avatar component.
 */
const presets = new Map<string, AnimationPreset>([["default", defaultPreset]]);

const characterOverrides = new Map<string, AnimationPreset>();

/** Register or replace a named preset. Existing callers retain the default. */
export function registerAnimationPreset(name: string, preset: AnimationPreset): void {
  if (!name.trim()) throw new Error("Animation preset name must not be empty");
  presets.set(name, { ...preset });
}

/** Register per-character status definitions. Pass undefined to clear it. */
export function registerCharacterAnimationOverride(
  characterId: string,
  override?: AnimationPreset,
): void {
  if (override) characterOverrides.set(characterId, { ...override });
  else characterOverrides.delete(characterId);
}

export function resolveAnimation(
  status: Status | undefined,
  characterId: string,
  preset = "default",
): AnimationDefinition {
  const normalized = !status || status === "stale" ? "idle" : status;
  return characterOverrides.get(characterId)?.[normalized] ??
    presets.get(preset)?.[normalized] ?? defaultPreset[normalized] ?? defaultPreset.idle;
}

/** Stable negative delay spreads looping avatars across their cycle. */
export function phaseDelay(identity: string): string {
  let hash = 2166136261;
  for (let index = 0; index < identity.length; index += 1) {
    hash ^= identity.charCodeAt(index);
    hash = Math.imul(hash, 16777619);
  }
  const seconds = (hash >>> 0) % 5000;
  return `-${(seconds / 1000).toFixed(3)}s`;
}
