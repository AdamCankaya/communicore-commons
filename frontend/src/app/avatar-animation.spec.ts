import { describe, expect, it } from "vitest";
import {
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
