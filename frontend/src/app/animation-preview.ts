import { signal } from "@angular/core";
import { AnimationStatus } from "./avatar-animation";

const stepMs = 1800;
const sequences: Record<"lifecycle" | "error", readonly AnimationStatus[]> = {
  lifecycle: ["idle", "thinking", "tool", "thinking", "done", "idle"],
  error: ["idle", "thinking", "tool", "error", "idle"],
};

/** One cancellable clock per open editor. It never reads or writes telemetry. */
export class AnimationPreviewController {
  readonly running = signal(false);
  readonly paused = signal(false);
  private timer: ReturnType<typeof setTimeout> | undefined;
  private sequence: readonly AnimationStatus[] = [];
  private index = 0;
  private remaining = stepMs;
  private dueAt = 0;

  constructor(private readonly show: (state: AnimationStatus) => void) {}

  start(kind: "lifecycle" | "error"): void {
    this.stop();
    this.sequence = sequences[kind];
    this.index = 0;
    this.remaining = stepMs;
    this.running.set(true);
    this.show(this.sequence[0]);
    this.schedule();
  }

  toggle(): void {
    if (this.paused()) {
      this.paused.set(false);
      if (this.running()) this.schedule();
      return;
    }
    if (this.running()) {
      this.remaining = Math.max(0, this.dueAt - Date.now());
      this.clearTimer();
    }
    this.paused.set(true);
  }

  stop(): void {
    this.clearTimer();
    this.running.set(false);
    this.paused.set(false);
    this.sequence = [];
    this.index = 0;
  }

  private schedule(): void {
    this.dueAt = Date.now() + this.remaining;
    this.timer = setTimeout(() => {
      this.index += 1;
      if (this.index >= this.sequence.length) {
        this.stop();
        return;
      }
      this.show(this.sequence[this.index]);
      this.remaining = stepMs;
      this.schedule();
    }, this.remaining);
  }

  private clearTimer(): void {
    if (this.timer !== undefined) clearTimeout(this.timer);
    this.timer = undefined;
  }
}
