import { ChangeDetectionStrategy, Component, inject, output, signal } from "@angular/core";
import { DashboardPrefs } from "./dashboard-prefs";
import { RosterConfigService } from "./services";

@Component({
  selector: "cc-runtime-settings",
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="runtime-settings-wrap">
      <button
        type="button"
        class="quiet-button runtime-settings-btn"
        [attr.aria-expanded]="open()"
        aria-controls="runtime-settings-panel"
        (click)="toggle()"
      >
        Display &amp; Settings
      </button>
      @if (open()) {
        <section
          id="runtime-settings-panel"
          class="runtime-settings-panel"
          aria-label="Display and runtime settings"
        >
          <div class="settings-grid">
            <label>
              <span>Card density</span>
              <select
                aria-label="Card density"
                [value]="prefs.density()"
                (change)="prefs.setDensity($any($event.target).value)"
              >
                <option value="comfortable">Comfortable</option>
                <option value="compact">Compact (side-dock)</option>
              </select>
            </label>
            <label class="settings-check">
              <input
                type="checkbox"
                [checked]="prefs.desktopAlerts()"
                (change)="prefs.setDesktopAlerts($any($event.target).checked)"
              />
              <span>Browser notifications (errors &amp; done &ge;10s)</span>
            </label>
            <label class="settings-check">
              <input
                type="checkbox"
                [checked]="prefs.soundAlerts()"
                (change)="prefs.setSoundAlerts($any($event.target).checked)"
              />
              <span>Subtle sound chime</span>
            </label>
          </div>
          @if (loaded()) {
            <form class="settings-form" (submit)="save($event)">
              <div class="eyebrow">RUNTIME CONFIG {{ demo() ? "(DEMO IN-MEMORY)" : "(config.toml)" }}</div>
              <div class="settings-grid">
                <label>
                  <span>Stale timeout (sec)</span>
                  <input type="number" min="1" [value]="staleTimeout()"
                    (input)="staleTimeout.set(+$any($event.target).value)" />
                </label>
                <label>
                  <span>History cap</span>
                  <input type="number" min="1" [value]="historyCap()"
                    (input)="historyCap.set(+$any($event.target).value)" />
                </label>
                <label class="settings-check">
                  <input type="checkbox" [checked]="redactPaths()"
                    (change)="redactPaths.set($any($event.target).checked)" />
                  <span>Redact home paths</span>
                </label>
                <label class="settings-check">
                  <input type="checkbox" [checked]="redactEnv()"
                    (change)="redactEnv.set($any($event.target).checked)" />
                  <span>Redact env assignments</span>
                </label>
              </div>
              <p class="settings-readonly">
                Listening on <b>{{ host() }}:{{ port() }}</b> · Active adapters: <b>{{ adapters().join(", ") }}</b> (restart required to change host, port, or watch folders).
              </p>
              <div class="settings-actions">
                <button type="submit" class="quiet-button" [disabled]="saving()">Save settings</button>
                <button type="button" class="quiet-button" (click)="open.set(false)">Close</button>
                @if (message()) { <span class="settings-msg" role="status">{{ message() }}</span> }
                @if (error()) { <span class="settings-err" role="alert">{{ error() }}</span> }
              </div>
            </form>
          }
        </section>
      }
    </div>
  `,
})
export class RuntimeSettingsComponent {
  protected readonly prefs = inject(DashboardPrefs);
  private readonly api = inject(RosterConfigService);

  readonly settingsSaved = output<{ history_cap: number }>();
  readonly open = signal(false);
  readonly loaded = signal(false);
  readonly saving = signal(false);
  readonly message = signal("");
  readonly error = signal("");
  readonly staleTimeout = signal(120);
  readonly historyCap = signal(100);
  readonly redactPaths = signal(true);
  readonly redactEnv = signal(true);
  readonly host = signal("127.0.0.1");
  readonly port = signal(4747);
  readonly adapters = signal<string[]>(["codex"]);
  readonly demo = signal(false);

  toggle(): void {
    const next = !this.open();
    this.open.set(next);
    if (next && !this.loaded()) {
      this.api.settings().subscribe({
        next: s => {
          this.staleTimeout.set(s.stale_timeout);
          this.historyCap.set(s.history_cap);
          this.redactPaths.set(s.redact_paths);
          this.redactEnv.set(s.redact_env);
          this.host.set(s.host);
          this.port.set(s.port);
          this.adapters.set(s.adapters ?? ["codex"]);
          this.demo.set(s.demo);
          this.loaded.set(true);
        },
        error: () => this.error.set("Could not load runtime settings."),
      });
    }
  }

  save(event: Event): void {
    event.preventDefault();
    this.saving.set(true);
    this.message.set("");
    this.error.set("");
    this.api.saveSettings({
      stale_timeout: Math.max(1, Math.floor(this.staleTimeout() || 1)),
      history_cap: Math.max(1, Math.floor(this.historyCap() || 1)),
      redact_paths: this.redactPaths(),
      redact_env: this.redactEnv(),
    }).subscribe({
      next: s => {
        this.saving.set(false);
        this.staleTimeout.set(s.stale_timeout);
        this.historyCap.set(s.history_cap);
        this.redactPaths.set(s.redact_paths);
        this.redactEnv.set(s.redact_env);
        this.settingsSaved.emit({ history_cap: s.history_cap });
        this.message.set(s.demo ? "Applied in memory (Demo Mode)." : "Saved to config.toml.");
      },
      error: () => {
        this.saving.set(false);
        this.error.set("Could not save runtime settings.");
      },
    });
  }
}
