import type { AnimationOverrides } from "./models";
import type { AnimationPresetId, AnimationStatus } from "./avatar-animation";

type Layer = "portrait" | "dots" | "ring" | "burst" | "decoration";
type LoopState = Exclude<AnimationStatus, "done" | "error">;
type EventState = Exclude<AnimationStatus, LoopState>;

interface EffectInfo {
  name: string;
  description: string;
  layers: readonly Layer[];
  durationMs: number;
  // Subtle uses restrained keyframes; Off always resolves to none.
  subtleMs: number;
}

type Definition = EffectInfo & (
  | { behavior: "continuous"; states: readonly LoopState[] }
  | { behavior: "once"; states: readonly EventState[] }
  | { behavior: "still"; states: readonly AnimationStatus[] }
);

export const displayStates = ["idle", "thinking", "tool", "done", "error"] as const;

// Only internal identifiers reach CSS. Durations are for one cycle, in milliseconds.
const definitions = {
  "gentle-breathing": {
    name: "Gentle breathing", description: "A slow rise and fall.",
    behavior: "continuous", states: ["idle"], durationMs: 5000, subtleMs: 8000, layers: ["portrait"],
  },
  "organic-sway": {
    name: "Organic sway", description: "Lean and grow like a stem in a breeze.",
    behavior: "continuous", states: ["idle"], durationMs: 5800, subtleMs: 8000, layers: ["portrait"],
  },
  floating: {
    name: "Floating", description: "Drift gently up and down.",
    behavior: "continuous", states: ["idle"], durationMs: 5500, subtleMs: 8000, layers: ["portrait"],
  },
  "mechanical-movement": {
    name: "Mechanical movement", description: "Move in small, precise steps.",
    behavior: "continuous", states: ["idle", "thinking", "tool"], durationMs: 2400, subtleMs: 4000, layers: ["portrait"],
  },
  "thinking-tilt": {
    name: "Thinking tilt", description: "Tilt the portrait from side to side.",
    behavior: "continuous", states: ["thinking"], durationMs: 2800, subtleMs: 4000, layers: ["portrait"],
  },
  "bouncing-dots": {
    name: "Bouncing dots", description: "Three dots rise in turn beside the portrait.",
    behavior: "continuous", states: ["thinking"], durationMs: 1150, subtleMs: 2000, layers: ["dots"],
  },
  "activity-orbit": {
    name: "Activity orbit", description: "A dashed ring circles the portrait.",
    behavior: "continuous", states: ["tool"], durationMs: 4000, subtleMs: 7000, layers: ["ring"],
  },
  "scanning-ring": {
    name: "Scanning ring", description: "A bright segment scans the rim in steps.",
    behavior: "continuous", states: ["tool"], durationMs: 2800, subtleMs: 6000, layers: ["ring"],
  },
  "soft-pulse": {
    name: "Soft pulse", description: "A warm glow fades in and out.",
    behavior: "continuous", states: ["idle", "thinking", "tool"], durationMs: 3000, subtleMs: 5000, layers: ["portrait"],
  },
  "soft-glow": {
    name: "Soft glow", description: "A single warm halo fades away.",
    behavior: "once", states: ["done"], durationMs: 1000, subtleMs: 1100, layers: ["portrait"],
  },
  "happy-bounce": {
    name: "Happy bounce", description: "Spring up once and settle.",
    behavior: "once", states: ["done"], durationMs: 720, subtleMs: 850, layers: ["portrait"],
  },
  "sparkle-burst": {
    name: "Sparkle burst", description: "A brief scatter of golden sparks.",
    behavior: "once", states: ["done"], durationMs: 700, subtleMs: 850, layers: ["burst"],
  },
  "flower-bloom": {
    name: "Flower bloom", description: "Tiny pink blossoms open around the portrait.",
    behavior: "once", states: ["done"], durationMs: 1050, subtleMs: 1150, layers: ["burst"],
  },
  "star-burst": {
    name: "Star burst", description: "Four bright stars flare and fade.",
    behavior: "once", states: ["done"], durationMs: 850, subtleMs: 950, layers: ["burst"],
  },
  "mechanical-celebration": {
    name: "Mechanical celebration", description: "A crisp, stepped victory motion.",
    behavior: "once", states: ["done"], durationMs: 800, subtleMs: 950, layers: ["portrait", "ring"],
  },
  "gentle-shake": {
    name: "Gentle shake", description: "Shake the portrait briefly.",
    behavior: "once", states: ["error"], durationMs: 520, subtleMs: 650, layers: ["portrait"],
  },
  "leaf-fold": {
    name: "Leaf fold", description: "Mimosa leaflets fold inward.",
    behavior: "once", states: ["error"], durationMs: 1100, subtleMs: 1250, layers: ["decoration"],
  },
  "warning-pulse": {
    name: "Warning pulse", description: "A red halo signals an error once.",
    behavior: "once", states: ["error"], durationMs: 700, subtleMs: 900, layers: ["burst"],
  },
  none: {
    name: "No animation", description: "Keep the portrait still and show its status.",
    behavior: "still", states: displayStates, durationMs: 0, subtleMs: 0, layers: [],
  },
} as const satisfies Record<string, Definition>;

export type EffectId = keyof typeof definitions;
export type RegisteredEffect = Definition & { id: EffectId };
export const animationEffects: readonly RegisteredEffect[] = (Object.keys(definitions) as EffectId[])
  .map(id => ({ id, ...definitions[id] }));

export function effectsFor(state: AnimationStatus) {
  return animationEffects.filter(effect => effect.states.some(candidate => candidate === state));
}

export function compatibleEffect(state: AnimationStatus, id: unknown) {
  return animationEffects.find(effect => effect.id === id && effect.states.some(candidate => candidate === state));
}

export function normalizeOverrides(value: unknown): AnimationOverrides {
  const result: AnimationOverrides = {};
  if (!value || typeof value !== "object" || Array.isArray(value)) return result;
  for (const state of displayStates) {
    if (!Object.hasOwn(value, state)) continue;
    const effect = compatibleEffect(state, (value as AnimationOverrides)[state]);
    if (effect) result[state] = effect.id;
  }
  return result;
}

const classic = {
  idle: "gentle-breathing", thinking: "thinking-tilt", tool: "activity-orbit",
  done: "happy-bounce", error: "gentle-shake",
} as const satisfies Record<AnimationStatus, EffectId>;

const defaults = new Map<AnimationPresetId, Partial<Record<AnimationStatus, EffectId>>>([
  ["classic", classic],
  ["calm", { done: "soft-glow" }],
  ["robotic", { idle: "mechanical-movement", thinking: "mechanical-movement", tool: "scanning-ring" }],
  ["botanical", { idle: "organic-sway", done: "flower-bloom", error: "leaf-fold" }],
  ["cosmic", { idle: "floating", done: "star-burst" }],
]);

export const noAnimation = animationEffects.find(effect => effect.id === "none")!;

export function inheritedEffect(preset: string, state: AnimationStatus): RegisteredEffect {
  if (preset === "static" || !displayStates.includes(state)) return noAnimation;
  const id = defaults.get(preset as AnimationPresetId)?.[state];
  return compatibleEffect(state, id) ?? compatibleEffect(state, classic[state]) ?? noAnimation;
}
