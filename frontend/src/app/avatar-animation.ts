import { Status } from "./models";

export type AnimationStatus = Exclude<Status, "stale">;
export type AvatarEffect = AnimationStatus | "still";

export interface AnimationDefinition {
  effect: AvatarEffect;
  once: boolean;
}

export type AnimationPreset = Partial<
  Record<AnimationStatus, AnimationDefinition>
>;

export interface AnimationPresetInfo {
  id: string;
  name: string;
  description: string;
  speed: number;
  intensity: number;
  easing: "smooth" | "spring" | "step";
  decoration: "spark" | "glow" | "scan" | "leaf" | "star" | "none";
}

export const animationPresets = [
  {
    id: "classic",
    name: "Classic",
    description: "Balanced, friendly movement.",
    speed: 1,
    intensity: 1,
    easing: "smooth",
    decoration: "spark",
  },
  {
    id: "energetic",
    name: "Energetic",
    description: "Quick movement with a springy finish.",
    speed: 1.25,
    intensity: 1.25,
    easing: "spring",
    decoration: "spark",
  },
  {
    id: "calm",
    name: "Calm",
    description: "Slow breathing and gentle, restrained motion.",
    speed: 0.72,
    intensity: 0.45,
    easing: "smooth",
    decoration: "glow",
  },
  {
    id: "robotic",
    name: "Robotic",
    description: "Precise stepped movement and scanning activity.",
    speed: 1,
    intensity: 0.8,
    easing: "step",
    decoration: "scan",
  },
  {
    id: "botanical",
    name: "Botanical",
    description: "Organic swaying with leafy accents.",
    speed: 0.85,
    intensity: 0.72,
    easing: "smooth",
    decoration: "leaf",
  },
  {
    id: "cosmic",
    name: "Cosmic",
    description: "A gentle float with orbiting particles.",
    speed: 0.9,
    intensity: 0.75,
    easing: "smooth",
    decoration: "star",
  },
  {
    id: "static",
    name: "Static",
    description: "A still portrait with status indicators.",
    speed: 1,
    intensity: 0,
    easing: "smooth",
    decoration: "none",
  },
] as const satisfies readonly AnimationPresetInfo[];
export type AnimationPresetId = (typeof animationPresets)[number]["id"];

export function resolvePreset(value: unknown) {
  return (
    animationPresets.find((preset) => preset.id === value) ??
    animationPresets[0]
  );
}

export function normalizePreset(value: unknown): AnimationPresetId {
  return resolvePreset(value).id;
}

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
const presets = new Map<string, AnimationPreset>([
  ["default", defaultPreset],
  ...animationPresets.map(({ id }) => [id, defaultPreset] as const),
]);

const characterOverrides = new Map<string, AnimationPreset>();

/** Register or replace a named preset. Existing callers retain the default. */
export function registerAnimationPreset(
  name: string,
  preset: AnimationPreset,
): void {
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
  if (preset === "static") return { effect: "still", once: false };
  const normalized = !status || status === "stale" ? "idle" : status;
  return (
    characterOverrides.get(characterId)?.[normalized] ??
    presets.get(preset)?.[normalized] ??
    defaultPreset[normalized] ??
    defaultPreset.idle
  );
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
