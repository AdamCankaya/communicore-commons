import { describe, expect, it } from "vitest";
import {
  animationEffects, effectsFor, inheritedEffect, normalizeOverrides, resolveMovement,
  normalizePreset,
  phaseDelay,
  registerAnimationPreset,
  registerCharacterAnimationOverride,
  resolveAnimation,
} from "./avatar-animation";

describe("avatar animation resolver", () => {
  it("defaults unknown or malformed preset values to Classic", () => {
    for (const value of [undefined, null, "", "unknown", "constructor", [], {}, "<script>", 1]) {
      expect(normalizePreset(value)).toBe("classic");
    }
  });

  it("keeps Static still even for one-shot states", () => {
    expect(resolveAnimation("done", "a", "static")).toEqual({ effect: "still", once: false });
  });

  it("maps missing and stale status to idle without a one-shot effect", () => {
    expect(resolveAnimation(undefined, "sprout")).toEqual({ effect: "idle", once: false });
    expect(resolveAnimation("stale", "sprout")).toEqual({ effect: "idle", once: false });
  });

  it("uses the existing telemetry states and marks only completion effects as one-shot", () => {
    expect(resolveAnimation("idle", "a").effect).toBe("idle");
    expect(resolveAnimation("thinking", "a").effect).toBe("thinking");
    expect(resolveAnimation("tool", "a").effect).toBe("tool");
    expect(resolveAnimation("done", "a")).toEqual({ effect: "done", once: true });
    expect(resolveAnimation("error", "a")).toEqual({ effect: "error", once: true });
  });

  it("resolves a registered preset and falls back for statuses it does not define", () => {
    registerAnimationPreset("quiet", { thinking: { effect: "idle", once: false } });
    expect(resolveAnimation("thinking", "a", "quiet")).toEqual({ effect: "idle", once: false });
    expect(resolveAnimation("tool", "a", "quiet")).toEqual({ effect: "tool", once: false });
  });

  it("applies and clears a character-specific override", () => {
    registerCharacterAnimationOverride("sprout", { tool: { effect: "thinking", once: false } });
    expect(resolveAnimation("tool", "sprout").effect).toBe("thinking");
    expect(resolveAnimation("tool", "nova").effect).toBe("tool");
    registerCharacterAnimationOverride("sprout");
    expect(resolveAnimation("tool", "sprout").effect).toBe("tool");
  });

  it("generates deterministic bounded phase delays", () => {
    const first = phaseDelay("project-a/sprout");
    expect(phaseDelay("project-a/sprout")).toBe(first);
    expect(phaseDelay("project-a/nova")).not.toBe(first);
    expect(Number.parseFloat(first)).toBeLessThanOrEqual(0);
    expect(Number.parseFloat(first)).toBeGreaterThan(-5);
  });
});

describe("named animation effects", () => {
  const states = ["idle", "thinking", "tool", "done", "error"] as const;
  const complete = {
    idle: "floating", thinking: "bouncing-dots", tool: "scanning-ring",
    done: "star-burst", error: "warning-pulse",
  };

  it("resolves all states independently, including stale through idle", () => {
    for (const state of states) {
      const result = resolveMovement(state, "a", "botanical", complete, "full");
      expect(result.animation.id).toBe(complete[state]);
      expect(result.custom).toBe(true);
      expect(resolveMovement(state, "a", "static", complete, "full").effect).toBe("still");
      expect(resolveMovement(state, "a", "cosmic", complete, "off").effect).toBe("still");
    }
    expect(resolveMovement("stale", "a", "classic", complete, "full").animation.id).toBe("floating");
  });

  it("keeps inheritance distinct from explicit still and changes only inherited defaults", () => {
    const overrides = { tool: "none", done: "sparkle-burst" };
    for (const preset of ["botanical", "cosmic"]) {
      expect(resolveMovement("tool", "a", preset, overrides, "full").effect).toBe("still");
      expect(resolveMovement("done", "a", preset, overrides, "full").animation.id).toBe("sparkle-burst");
      expect(resolveMovement("idle", "a", preset, overrides, "full").animation.id)
        .toBe(preset === "botanical" ? "organic-sway" : "floating");
    }
    expect(inheritedEffect("botanical", "error").id).toBe("leaf-fold");
    expect(inheritedEffect("botanical", "done").id).toBe("flower-bloom");
    expect(inheritedEffect("unknown", "idle").id).toBe("gentle-breathing");
  });

  it("only admits compatible named effects and safe metadata", () => {
    expect(new Set(animationEffects.map(e => e.id)).size).toBe(animationEffects.length);
    for (const state of states) {
      for (const animation of animationEffects) {
        const overrides = { [state]: animation.id };
        const valid = effectsFor(state).includes(animation);
        expect(normalizeOverrides(overrides)).toEqual(valid ? overrides : {});
        const result = resolveMovement(state, "a", "classic", overrides, "subtle");
        if (!valid) expect(result.custom).toBe(false);
        else {
          expect(result.duration).toBe(animation.subtleMs);
          expect(result.animation.id).toBe(animation.id);
          if (animation.id !== "none") {
            expect(animation.durationMs).toBeGreaterThan(0);
            expect(animation.layers.length).toBeGreaterThan(0);
            expect(animation.behavior).toBe(["done", "error"].includes(state) ? "once" : "continuous");
          }
        }
      }
    }
    expect(normalizeOverrides({ stale: "floating", done: "<script>", error: "none", tool: ["none"] }))
      .toEqual({ error: "none" });
    expect(resolveMovement("done", "a", "botanical", { done: "soft-pulse" }, "full").animation.id).toBe("flower-bloom");
    expect(resolveMovement("bad" as never, "a", "unknown", {}, "full").effect).toBe("still");
  });
});
