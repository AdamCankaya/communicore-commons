import { DOCUMENT } from "@angular/common";
import { ChangeDetectionStrategy, Component, DestroyRef, Injectable, computed, inject, signal } from "@angular/core";

export type MotionPreferenceValue = "system" | "full" | "subtle" | "off";
export type EffectiveMotion = Exclude<MotionPreferenceValue, "system">;

const STORAGE_KEY = "communicore.motion-preference.v1";
const MOTION_VALUES: readonly MotionPreferenceValue[] = ["system", "full", "subtle", "off"];

@Injectable({ providedIn: "root" })
export class MotionPreference {
  private readonly document = inject(DOCUMENT);
  private readonly mediaQuery = this.document.defaultView?.matchMedia?.("(prefers-reduced-motion: reduce)");
  readonly preference = signal<MotionPreferenceValue>(this.readPreference());
  readonly reducedMotion = signal(this.mediaQuery?.matches ?? false);
  readonly hidden = signal(this.document.visibilityState === "hidden");

  readonly effective = computed<EffectiveMotion>(() => {
    const value = this.preference();
    if (value === "system") return this.reducedMotion() ? "off" : "full";
    return value;
  });

  constructor() {
    this.mediaQuery?.addEventListener?.("change", this.onMotionPreferenceChange);
    this.document.addEventListener("visibilitychange", this.onVisibilityChange);
    inject(DestroyRef).onDestroy(() => {
      this.mediaQuery?.removeEventListener?.("change", this.onMotionPreferenceChange);
      this.document.removeEventListener("visibilitychange", this.onVisibilityChange);
    });
  }

  set(value: MotionPreferenceValue): void {
    if (!MOTION_VALUES.includes(value)) return;
    this.preference.set(value);
    try {
      this.document.defaultView?.localStorage.setItem(STORAGE_KEY, value);
    } catch {
      // Storage can be unavailable in private browsing or restricted contexts.
    }
  }

  private readonly onMotionPreferenceChange = (event: MediaQueryListEvent): void => {
    this.reducedMotion.set(event.matches);
  };

  private readonly onVisibilityChange = (): void => {
    this.hidden.set(this.document.visibilityState === "hidden");
  };

  private readPreference(): MotionPreferenceValue {
    try {
      const saved = this.document.defaultView?.localStorage.getItem(STORAGE_KEY);
      return MOTION_VALUES.includes(saved as MotionPreferenceValue)
        ? (saved as MotionPreferenceValue)
        : "system";
    } catch {
      return "system";
    }
  }
}

@Component({
  selector: "app-motion-picker",
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <label class="motion-picker">
      <span>Motion</span>
      <select aria-label="Motion preference" [value]="motion.preference()" (change)="select($event)">
        <option value="system">System</option>
        <option value="full">Full</option>
        <option value="subtle">Subtle</option>
        <option value="off">Off</option>
      </select>
    </label>
  `,
  styles: [`
    :host { display: inline-block; }
    .motion-picker { display: inline-flex; align-items: center; gap: 8px; color: #fff0cf; font: 12px "IBM Plex Mono", ui-monospace, monospace; }
    select { min-height: 34px; padding: 5px 9px; border: 1px solid #7185a8; border-radius: 5px; background: #122344; color: #fff0cf; font: inherit; cursor: pointer; }
    select:focus-visible { outline: 2px solid #75e2cf; outline-offset: 2px; }
    @media (max-width: 560px) { .motion-picker { gap: 5px; } select { max-width: 108px; } }
  `],
})
export class MotionPickerComponent {
  readonly motion = inject(MotionPreference);

  select(event: Event): void {
    const value = (event.target as HTMLSelectElement).value;
    if (MOTION_VALUES.includes(value as MotionPreferenceValue)) {
      this.motion.set(value as MotionPreferenceValue);
    }
  }
}
