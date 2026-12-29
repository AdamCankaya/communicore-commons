import { ComponentFixture, TestBed } from "@angular/core/testing";
import { AnimatedAvatarComponent } from "./animated-avatar";
import { MotionPreference } from "./motion-preference";

describe("AnimatedAvatarComponent", () => {
  let fixture: ComponentFixture<AnimatedAvatarComponent>;

  beforeEach(() => {
    TestBed.resetTestingModule();
    localStorage.clear();
    fixture = TestBed.createComponent(AnimatedAvatarComponent);
    fixture.componentRef.setInput("src", "/media/sprout?v=1");
    fixture.componentRef.setInput("identity", "project-a:runtime-1");
    fixture.componentRef.setInput("characterId", "sprout");
  });

  function frame(): HTMLElement {
    fixture.detectChanges();
    return fixture.nativeElement.querySelector(".avatar-frame") as HTMLElement;
  }

  for (const preset of ["classic", "energetic", "calm", "robotic", "botanical", "cosmic", "static"]) {
    it(`renders every state and respects motion settings for ${preset}`, () => {
      fixture.componentRef.setInput("preset", preset);
      const motion = TestBed.inject(MotionPreference);
      for (const mode of ["full", "subtle", "off"] as const) {
        motion.set(mode);
        for (const status of ["idle", "thinking", "tool", "done", "error", "stale"]) {
          fixture.componentRef.setInput("status", status);
          const root = frame();
          const display = status === "stale" ? "idle" : status;
          expect(root.classList.contains("preset-" + preset)).toBe(true);
          expect(root.querySelector(".status-orbit." + display)).toBeTruthy();
          if (mode !== "full") expect(root.classList.contains("motion-" + mode)).toBe(true);
          if (preset === "static" || mode !== "off") {
            expect(root.classList.contains("effect-" + (preset === "static" ? "still" : display))).toBe(true);
          }
        }
      }
    });
  }

  it("restarts a preview one-shot only when replay changes", () => {
    fixture.componentRef.setInput("replay", 0);
    fixture.componentRef.setInput("status", "done");
    const initial = frame();
    expect(initial.classList.contains("effect-still")).toBe(true);
    fixture.componentRef.setInput("replay", 1);
    const replayed = frame();
    expect(replayed).not.toBe(initial);
    expect(replayed.classList.contains("effect-done")).toBe(true);
    expect(frame()).toBe(replayed);
  });

  it("applies overrides to telemetry without replaying on repeated catalog updates", () => {
    const ref = fixture.componentRef;
    ref.setInput("preset", "cosmic");
    ref.setInput("overrides", { thinking: "none", done: "flower-bloom", error: "leaf-fold" });
    ref.setInput("status", "thinking");
    expect(frame().classList.contains("effect-still")).toBe(true);
    expect(frame().classList.contains("decor-star")).toBe(false);
    ref.setInput("status", "done");
    const root = frame();
    expect(root.classList.contains("fx-flower-bloom")).toBe(true);
    ref.setInput("overrides", { done: "flower-bloom", error: "leaf-fold" });
    expect(frame()).toBe(root);
    ref.setInput("status", "error");
    expect(frame().classList.contains("fx-leaf-fold")).toBe(true);
    ref.setInput("overrides", { error: "warning-pulse" });
    expect(frame().classList.contains("effect-still")).toBe(true);
    ref.setInput("status", "tool");
    frame();
    TestBed.inject(MotionPreference).set("off");
    ref.setInput("status", "error");
    expect(frame().classList.contains("effect-still")).toBe(true);
    TestBed.inject(MotionPreference).set("full");
    expect(frame().classList.contains("effect-still")).toBe(true);
  });

  it("uses the supplied portrait and keeps the stable status indicator", () => {
    fixture.componentRef.setInput("status", "thinking");
    const root = frame();
    expect(root.querySelector("img.avatar")?.getAttribute("src")).toBe("/media/sprout?v=1");
    expect(root.querySelector(".status-orbit")?.classList.contains("thinking")).toBe(true);
    expect(root.querySelectorAll(".thought-dots i").length).toBe(3);
  });

  it("does not play completion or error effects on initial render", () => {
    fixture.componentRef.setInput("status", "done");
    expect(frame().classList.contains("effect-still")).toBe(true);
    fixture.destroy();
    fixture = TestBed.createComponent(AnimatedAvatarComponent);
    fixture.componentRef.setInput("src", "/media/nova");
    fixture.componentRef.setInput("identity", "project-a:runtime-2");
    fixture.componentRef.setInput("characterId", "nova");
    fixture.componentRef.setInput("status", "error");
    expect(frame().classList.contains("effect-still")).toBe(true);
  });

  it("plays one-shot effects only on telemetry transitions", () => {
    fixture.componentRef.setInput("status", "thinking");
    frame();
    fixture.componentRef.setInput("status", "done");
    expect(frame().classList.contains("effect-done")).toBe(true);
    fixture.componentRef.setInput("status", "done");
    expect(frame().classList.contains("effect-done")).toBe(true);
    TestBed.inject(MotionPreference).set("off");
    frame();
    TestBed.inject(MotionPreference).set("full");
    expect(frame().classList.contains("effect-still")).toBe(true);
  });

  it("clears a previous event when the character assignment changes", () => {
    fixture.componentRef.setInput("status", "thinking");
    frame();
    fixture.componentRef.setInput("status", "done");
    frame();
    fixture.componentRef.setInput("characterId", "nova");
    expect(frame().classList.contains("effect-still")).toBe(true);
    fixture.componentRef.setInput("status", "error");
    expect(frame().classList.contains("effect-error")).toBe(true);
  });

  it("does not replay a completion received while hidden or on a replacement runtime", () => {
    const motion = TestBed.inject(MotionPreference);
    fixture.componentRef.setInput("status", "tool");
    frame();
    motion.hidden.set(true);
    fixture.componentRef.setInput("status", "done");
    frame();
    motion.hidden.set(false);
    expect(frame().classList.contains("effect-still")).toBe(true);
    fixture.componentRef.setInput("identity", "project-a:runtime-2");
    fixture.componentRef.setInput("status", "error");
    expect(frame().classList.contains("effect-still")).toBe(true);
  });

  it("treats stale as idle and supports a missing status", () => {
    fixture.componentRef.setInput("status", "stale");
    expect(frame().classList.contains("effect-idle")).toBe(true);
    expect(fixture.nativeElement.querySelector(".status-orbit")?.classList.contains("idle")).toBe(true);
    fixture.componentRef.setInput("status", undefined);
    expect(frame().classList.contains("effect-idle")).toBe(true);
  });

  it("keeps portrait rendering independent from motion preference changes", () => {
    fixture.componentRef.setInput("status", "tool");
    const root = frame();
    TestBed.inject(MotionPreference).set("off");
    expect(frame()).toBe(root);
    expect(root.classList.contains("motion-off")).toBe(true);
    expect(root.querySelector("img.avatar")?.getAttribute("src")).toBe("/media/sprout?v=1");
  });
});
