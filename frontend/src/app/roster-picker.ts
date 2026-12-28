import { ChangeDetectionStrategy, Component, inject, signal } from "@angular/core";
import { takeUntilDestroyed } from "@angular/core/rxjs-interop";
import { catchError, EMPTY, startWith, switchMap } from "rxjs";
import { AgentStoreService, AgentStreamService, RosterConfigService, RosterId, RosterSelection } from "./services";

@Component({
  selector: "cc-roster-picker",
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    @if (selection(); as current) {
      <label>Roster
        <select #picker [disabled]="busy()" (change)="choose(picker)" aria-label="Roster">
          @for (key of current.choices; track key) {
            <option [value]="key" [selected]="current.active === key">{{ names[key] }}</option>
          }
        </select>
      </label>
    }
    <span class="sr-only" aria-live="polite">{{ message() }}</span>
    @if (error()) { <span role="alert">{{ error() }}</span> }
  `,
  styles: [`
    :host { display: inline-flex; flex-direction: column; gap: .25rem; }
    label { display: flex; align-items: center; gap: .6rem; font: 600 .85rem "Space Grotesk", sans-serif; }
    select { padding: .48rem .65rem; border: 1px solid #8aa4c4; border-radius: .4rem;
      background: #102343; color: #fff1ce; font: inherit; cursor: pointer; }
    select:focus-visible { outline: 3px solid #ffcf67; outline-offset: 3px; }
    [role=alert] { font-size: .85rem; max-width: 20rem; }
  `],
})
export class RosterPicker {
  private readonly api = inject(RosterConfigService);
  private readonly store = inject(AgentStoreService);
  readonly names: Record<string, string> = { classic: "Classic", pavilion: "Pavilion Crew", basil: "BASIL", custom: "Custom" };
  readonly selection = signal<RosterSelection | null>(null);
  readonly busy = signal(false);
  readonly message = signal("");
  readonly error = signal("");

  constructor() {
    inject(AgentStreamService).rosterEvents.pipe(
      startWith(null),
      switchMap(() => this.api.selection().pipe(catchError(() => EMPTY))),
      takeUntilDestroyed(),
    ).subscribe(value => this.selection.set(value));
  }

  choose(picker: HTMLSelectElement): void {
    const prior = this.selection();
    const key = picker.value as RosterId;
    if (!prior || this.busy() || !prior.choices.includes(key)) return;
    this.busy.set(true);
    this.error.set("");
    this.api.activate(key).subscribe({
      next: people => {
        this.store.setRoster(people);
        this.selection.set({ ...prior, active: key });
        this.message.set(this.names[key] + " roster active for this session.");
        this.busy.set(false);
      },
      error: () => {
        picker.value = prior.active;
        this.error.set("Could not switch rosters. Check the roster and portraits.");
        this.busy.set(false);
      },
    });
  }
}
