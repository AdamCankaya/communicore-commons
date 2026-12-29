import {
  ChangeDetectionStrategy,
  Component,
  computed,
  effect,
  input,
  OnChanges,
  SimpleChanges,
  inject,
  signal,
} from "@angular/core";
import { Status } from "./models";
import { AvatarEffect, phaseDelay, resolveAnimation } from "./avatar-animation";
import { MotionPreference } from "./motion-preference";

type Effect = AvatarEffect | "still";

@Component({
  selector: "app-animated-avatar",
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  styleUrl: "./animated-avatar.css",
  template: `
    <span class="avatar-frame"
      [class]="'avatar-frame effect-' + effect()"
      [class.motion-off]="motion.effective() === 'off'"
      [class.motion-subtle]="motion.effective() === 'subtle'"
      [class.document-hidden]="motion.hidden()"
      [style.--stagger]="stagger()"
    >
      <span class="portrait-motion">
        <img class="avatar" [src]="src()" alt="" draggable="false" />
      </span>
      <span class="thought-dots" aria-hidden="true"><i></i><i></i><i></i></span>
      <span class="burst" aria-hidden="true"><i></i><i></i><i></i><i></i></span>
      <span class="status-orbit" [class]="'status-orbit ' + displayStatus()" aria-hidden="true"><i></i></span>
    </span>
  `,
})
export class AnimatedAvatarComponent implements OnChanges {
  readonly src = input.required<string>();
  readonly identity = input.required<string>();
  readonly characterId = input.required<string>();
  readonly status = input<Status | undefined>(undefined);
  readonly preset = input<string | undefined>(undefined);

  protected readonly motion = inject(MotionPreference);
  protected readonly effect = signal<Effect>("still");
  protected readonly displayStatus = computed(() => {
    const status = this.status();
    return !status || status === "stale" ? "idle" : status;
  });
  protected readonly stagger = computed(() => phaseDelay(this.identity()));

  constructor() {
    // Discard one-shots when motion stops. Restoring motion must not replay them.
    effect(() => {
      if ((this.motion.effective() === "off" || this.motion.hidden()) &&
          (this.effect() === "done" || this.effect() === "error")) {
        this.effect.set("still");
      }
    });
  }

  ngOnChanges(changes: SimpleChanges): void {
    const statusChange = changes["status"];
    const reset = changes["identity"] || changes["characterId"] || changes["preset"];
    if (!reset && !statusChange) return; // URL refresh only
    const definition = resolveAnimation(this.status(), this.characterId(), this.preset());
    const transitioned = !reset && statusChange && !statusChange.firstChange;
    this.effect.set(definition.once && !transitioned ? "still" : definition.effect);
  }
}
