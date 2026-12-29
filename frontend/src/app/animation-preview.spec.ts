import { afterEach, describe, expect, it, vi } from "vitest";
import { AnimationPreviewController } from "./animation-preview";

describe("AnimationPreviewController", () => {
  afterEach(() => vi.useRealTimers());

  it("plays lifecycle and error sequences in order", () => {
    vi.useFakeTimers();
    const states: string[] = [];
    const preview = new AnimationPreviewController((state) =>
      states.push(state),
    );
    preview.start("lifecycle");
    expect(states).toEqual(["idle"]);
    vi.advanceTimersByTime(1800 * 6);
    expect(states).toEqual([
      "idle",
      "thinking",
      "tool",
      "thinking",
      "done",
      "idle",
    ]);
    expect(preview.running()).toBe(false);
    preview.start("error");
    expect(states.at(-1)).toBe("idle");
    vi.advanceTimersByTime(1800 * 5);
    expect(states.slice(-5)).toEqual([
      "idle",
      "thinking",
      "tool",
      "error",
      "idle",
    ]);
    expect(preview.running()).toBe(false);
  });

  it("pauses, resumes, cancels and cleans up the only active sequence", () => {
    vi.useFakeTimers();
    const states: string[] = [];
    const preview = new AnimationPreviewController((state) =>
      states.push(state),
    );
    preview.start("lifecycle");
    vi.advanceTimersByTime(500);
    preview.toggle();
    expect(preview.paused()).toBe(true);
    vi.advanceTimersByTime(5000);
    expect(states).toEqual(["idle"]);
    preview.toggle();
    vi.advanceTimersByTime(1299);
    expect(states).toEqual(["idle"]);
    preview.start("error");
    expect(vi.getTimerCount()).toBe(1);
    expect(states).toEqual(["idle", "idle"]);
    preview.stop();
    expect(vi.getTimerCount()).toBe(0);
    expect(preview.running()).toBe(false);
  });

  it("can pause a manually selected preview without starting a timer", () => {
    vi.useFakeTimers();
    const preview = new AnimationPreviewController(() => undefined);
    preview.toggle();
    expect(preview.paused()).toBe(true);
    expect(vi.getTimerCount()).toBe(0);
    preview.stop();
    expect(preview.paused()).toBe(false);
  });
});
