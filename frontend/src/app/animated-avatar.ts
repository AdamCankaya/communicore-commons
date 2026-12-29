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
import { AnimationOverrides, Status } from "./models";
import {
  resolvePreset,
  phaseDelay,
  resolveMovement,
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
        [class.preview-paused]="paused()"
        [class.custom-effect]="movement().custom"
        [style.--duration]="movement().duration + 'ms'"
        [class.document-hidden]="motion.hidden()"
        [style.--stagger]="stagger()"
        [class]="
          'avatar-frame effect-' +
          (movement().custom && effect() !== 'still' ? 'custom' : effect()) +
          ' fx-' +
          effectClass() +
          ' preset-' +
          basePreset().id +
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
  readonly paused = input(false);
  readonly overrides = input<AnimationOverrides>();

  protected readonly motion = inject(MotionPreference);
  protected readonly movement = computed(() => resolveMovement(
    this.status(), this.characterId(), this.preset(), this.overrides(), this.motion.effective(),
  ));
  private readonly eventToPlay = signal<string | null>(null);
  protected readonly effect = computed(() => {
    const { animation, effect } = this.movement();
    return animation.behavior === "once" && this.eventToPlay() !== animation.id ? "still" : effect;
  });
  protected readonly displayStatus = computed(() => {
    const status = this.status();
    return !status || status === "stale" ? "idle" : status;
  });
  protected readonly stagger = computed(() => phaseDelay(this.identity()));
  protected readonly basePreset = computed(() => resolvePreset(this.preset()));
  protected readonly effectClass = computed(() => {
    const movement = this.movement();
    if (this.effect() === "still") return "none";
    // Existing presets keep their composite state choreography. Botanical
    // also uses the named bloom and fold primitives for its two transitions.
    return movement.custom || (this.basePreset().id === "botanical" && movement.animation.behavior === "once")
      ? movement.animation.id : "inherited";
  });
  protected readonly presetInfo = computed(() => {
    const movement = this.movement();
    // An override replaces the entire inherited effect, including decorative loops.
    return resolvePreset(movement.custom || movement.effect === "still" ? "classic" : this.preset());
  });

  constructor() {
    // Discard one-shots when motion stops. Restoring motion must not replay them.
    effect(() => {
      if (this.motion.effective() === "off" || this.motion.hidden()) {
        this.eventToPlay.set(null);
      }
    });
  }

  ngOnChanges(changes: SimpleChanges): void {
    const reset = changes["identity"] || changes["characterId"] || changes["preset"];
    const replay = changes["replay"] && !changes["replay"].firstChange;
    const transition = !reset && changes["status"] && !changes["status"].firstChange;
    const { animation } = this.movement();
    if (replay || transition) {
      this.eventToPlay.set(animation.behavior === "once" && !this.motion.hidden() ? animation.id : null);
    } else if (reset || this.eventToPlay() !== animation.id) {
      this.eventToPlay.set(null);
    }
  }
}
