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
import {
  AvatarEffect,
  resolvePreset,
  phaseDelay,
  resolveAnimation,
} from "./avatar-animation";
import { MotionPreference } from "./motion-preference";

@Component({
  selector: "app-animated-avatar",
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  styleUrl: "./animated-avatar.css",
  template: `
    <!-- Recreate only on an explicit preview replay to restart finished CSS keyframes. -->
    @for (cycle of [replay()]; track cycle) {
      <span
        class="avatar-frame"
        [class.motion-off]="motion.effective() === 'off'"
        [class.motion-subtle]="motion.effective() === 'subtle'"
        [class.document-hidden]="motion.hidden()"
        [style.--stagger]="stagger()"
        [class]="
          'avatar-frame effect-' +
          effect() +
          ' preset-' +
          presetInfo().id +
          ' ease-' +
          presetInfo().easing +
          ' decor-' +
          presetInfo().decoration
        "
        [style.--speed]="presetInfo().speed"
        [style.--intensity]="presetInfo().intensity"
      >
        <span class="portrait-motion">
          <img class="avatar" [src]="src()" alt="" draggable="false" />
        </span>
        <span class="thought-dots" aria-hidden="true"
          ><i></i><i></i><i></i
        ></span>
        <span class="burst" aria-hidden="true"
          ><i></i><i></i><i></i><i></i
        ></span>
        <span class="decorative" aria-hidden="true"><i></i><i></i><i></i></span>
        <span
          class="status-orbit"
          [class]="'status-orbit ' + displayStatus()"
          aria-hidden="true"
          ><i></i
        ></span>
      </span>
    }
  `,
})
export class AnimatedAvatarComponent implements OnChanges {
  readonly src = input.required<string>();
  readonly identity = input.required<string>();
  readonly characterId = input.required<string>();
  readonly status = input<Status | undefined>(undefined);
  readonly preset = input<string | undefined>(undefined);
  readonly replay = input(0);

  protected readonly motion = inject(MotionPreference);
  protected readonly effect = signal<AvatarEffect>("still");
  protected readonly displayStatus = computed(() => {
    const status = this.status();
    return !status || status === "stale" ? "idle" : status;
  });
  protected readonly stagger = computed(() => phaseDelay(this.identity()));
  protected readonly presetInfo = computed(() => resolvePreset(this.preset()));

  constructor() {
    // Discard one-shots when motion stops. Restoring motion must not replay them.
    effect(() => {
      if (
        (this.motion.effective() === "off" || this.motion.hidden()) &&
        (this.effect() === "done" || this.effect() === "error")
      ) {
        this.effect.set("still");
      }
    });
  }

  ngOnChanges(changes: SimpleChanges): void {
    const statusChange = changes["status"];
    const reset =
      changes["identity"] || changes["characterId"] || changes["preset"];
    const replay = changes["replay"] && !changes["replay"].firstChange;
    if (!reset && !statusChange && !replay) return; // URL refresh only
    const definition = resolveAnimation(
      this.status(),
      this.characterId(),
      this.presetInfo().id,
    );
    const transitioned = !reset && statusChange && !statusChange.firstChange;
    this.effect.set(
      definition.once && !transitioned && !replay ? "still" : definition.effect,
    );
  }
}
