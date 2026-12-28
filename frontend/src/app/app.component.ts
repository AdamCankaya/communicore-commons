import {
  ChangeDetectionStrategy,
  Component,
  HostListener,
  OnInit,
  computed,
  inject,
  signal,
} from "@angular/core";
import { DatePipe } from "@angular/common";
import {
  AgentStoreService,
  AgentStreamService,
  RosterConfigService,
} from "./services";
import { Live, Persona } from "./models";

@Component({
  selector: "cc-root",
  standalone: true,
  imports: [DatePipe],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <header class="topbar">
      <a class="brand" href="/"
        ><span class="mark" aria-hidden="true"></span
        ><span>CommuniCore <b>Commons</b></span></a
      >
      <div class="top-meta">
        <span class="eyebrow">LOCAL AGENT OBSERVATORY</span
        ><span class="connection" [class.offline]="!stream.connected()"
          ><i aria-hidden="true"></i
          >{{ stream.connected() ? "Live connection" : "Reconnecting" }}</span
        >
      </div>
    </header>
    <main id="main">
      <section class="intro">
        <div>
          <div class="eyebrow">PROJECT ACTIVITY</div>
          <h1>The Commons</h1>
          <p class="lede">
            Follow your agents’ tasks and open a card to see recent activity.
          </p>
        </div>
        <div class="summary">
          <span class="summary-number">{{
            store.personas().length.toString().padStart(2, "0")
          }}</span><span class="summary-label"
            >CHARACTERS<br />IN THE ROSTER</span
          >
        </div>
      </section>
      <section
        class="notice"
        [class.notice-error]="!stream.connected()"
        aria-label="Connection and diagnostics"
      >
        <span class="notice-symbol" aria-hidden="true">{{
          stream.connected() ? "◈" : "!"
        }}</span>
        <div class="notice-copy">
          <strong>{{
            stream.connected()
              ? "Connected to your local Commons"
              : "Live updates paused"
          }}</strong><span aria-live="polite">{{ warning() }}</span>
        </div>
        <button class="quiet-button" (click)="reload()" [disabled]="busy()">
          {{ busy() ? "Refreshing…" : "Reload roster" }}
          <span aria-hidden="true">↻</span>
        </button>
      </section>
      <nav class="filters" aria-label="Filter characters">
        <div class="filter-group" role="group" aria-label="Character status">
          @for (f of filters; track f.id) {
            <button
              [attr.aria-pressed]="filter() === f.id"
              (click)="filter.set(f.id)"
            >
              {{ f.name }} <span class="filter-count">{{ count(f.id) }}</span>
            </button>
          }
        </div>
        <label class="workspace-select"
          >WORKSPACE
          <select
            aria-label="Filter by workspace"
            [value]="workspaceFilter()"
            (change)="workspaceFilter.set($any($event.target).value)"
          >
            <option value="all">All selected workspaces</option>
            @for (w of workspaces(); track w) {
              <option [value]="w">{{ w }}</option>
            }
          </select></label
        >
        <div class="grid-label">
          {{ visible().length }} CHARACTERS
          <span aria-hidden="true">·</span> LIVE ROSTER
        </div>
      </nav>
      <section
        class="roster"
        aria-label="Character roster"
        aria-describedby="roster-help"
      >
        @for (
          entry of visible();
          track entry.live ? entry.live.workspace + ":" + entry.live.runtime_id : "idle:" + entry.persona.id;
          let i = $index
        ) {
          <article
            class="card"
            [class.card-selected]="selectedRuntime() === entry.live?.runtime_id"
            [style.--card-index]="i"
          >
            <button
              class="card-open"
              (click)="open(entry.persona, entry.live, $event)"
            >
              <span class="sr-only">Inspect </span>
              <span class="avatar-wrap"
                ><img
                  [src]="avatar(entry.persona)"
                  alt=""
                  class="avatar" /><span
                  class="status-orbit"
                  [class]="'status-orbit ' + (entry.live?.status ?? 'idle')"
                  aria-hidden="true"
                  ><i></i></span></span
              ><span class="card-top"
                ><span class="card-name">{{ entry.persona.name }}</span
                ><span class="role">{{
                  entry.persona.read_only
                    ? "READ ONLY"
                    : (entry.persona.role_tags[0] ?? "COMMUNITY")
                }}</span></span
              ><span class="state-line"
                ><span class="state-icon" aria-hidden="true"
                  ><svg viewBox="0 0 16 16">
                    @switch (entry.live?.status) {
                      @case ("done") { <path d="M2 8l4 4 8-9"/> }
                      @case ("error") { <path d="M8 2v7m0 3v1"/> }
                      @case ("thinking") { <path d="M2 8h1m4 0h1m4 0h1"/> }
                      @case ("tool") { <path d="M5 4L1 8l4 4m6-8 4 4-4 4M9 2 7 14"/> }
                      @case ("stale") { <path d="M8 3v5l3 2"/><circle cx="8" cy="8" r="7"/> }
                      @default { <circle cx="8" cy="8" r="4"/> }
                    }</svg></span
                >{{ entry.live?.status ?? "idle" }}</span
              ><span class="task">{{
                entry.live?.current_task || "Waiting for the next turn"
              }}</span
              ><span class="card-foot"
                ><span class="workspace">{{
                  entry.live?.workspace || "Available"
                }}</span
                ><span class="turns"
                  >{{ entry.live?.turn_count ?? 0 }} {{ entry.live?.turn_count === 1 ? "turn" : "turns" }}</span
                ></span
              >
            </button>
          </article>
        } @empty {
          <div class="empty">
            <span class="empty-icon" aria-hidden="true">◎</span>
            <h2>No characters in this view</h2>
            <p>Try another filter or reload the roster.</p>
          </div>
        }
      </section>
      <p class="sr-only" id="roster-help">
        Select a character card to open their details. Each card is available in
        the tab order.
      </p>
      <footer class="footer">
        <span
          ><span class="footer-mark" aria-hidden="true">✳</span> A quiet corner
          of the future</span
        ><span>LOCAL ONLY <i></i> PRIVATE BY DESIGN</span>
      </footer>
    </main>
    @if (drawerView(); as item) {
      <div class="scrim" (click)="close()" aria-hidden="true"></div>
      <aside
        class="drawer"
        role="dialog"
        aria-modal="true"
        [attr.aria-labelledby]="'drawer-title'"
      >
        <div class="drawer-head">
          <div class="eyebrow">
            PAVILION NOTES <span>· {{ item.persona.id }}</span>
          </div>
          <button
            class="close-button"
            (click)="close()"
            aria-label="Close Pavilion Notes"
          >
            ×
          </button>
        </div>
        <div class="drawer-person">
          <img
            [src]="avatar(item.persona)"
            [alt]="item.persona.name + ' avatar'"
          />
          <div>
            <span class="eyebrow">CHARACTER PROFILE</span>
            <h2 id="drawer-title">{{ item.persona.name }}</h2>
            <span class="role">{{
              item.persona.read_only
                ? "READ ONLY"
                : item.persona.role_tags.join(" · ")
            }}</span>
          </div>
        </div>
        <div class="drawer-section">
          <div class="eyebrow">PERSONALITY</div>
          <p>{{ item.persona.personality }}</p>
        </div>
        <div class="drawer-section">
          <div class="eyebrow">BACKSTORY</div>
          <p>{{ item.persona.background }}</p>
        </div>
        <div class="drawer-section">
          <div class="eyebrow">CURRENT TASK</div>
          <p>{{ item.live?.current_task || "Waiting for the next turn." }}</p>
        </div>
        <div class="drawer-section runtime">
          <div class="eyebrow">CURRENT PRESENCE</div>
          <div class="runtime-grid">
            <span>STATUS</span><b>{{ item.live?.status ?? "idle" }}</b
            ><span>WORKSPACE</span
            ><b>{{ item.live?.workspace ?? "Available" }}</b
            ><span>THREAD</span
            ><b class="mono">{{
              item.live?.runtime_id ?? "No active thread"
            }}</b
            ><span>TURN COUNT</span><b>{{ item.live?.turn_count ?? 0 }}</b>
          </div>
        </div>
        <div class="drawer-section">
          <label class="eyebrow" for="assign">ASSIGN A CHARACTER</label>
          <div class="assign-row">
            <select
              id="assign"
              [value]="item.persona.id"
              (change)="rebind(item, $any($event.target).value)"
              [disabled]="!item.live"
            >
              <option [value]="item.persona.id">{{ item.persona.name }}</option>
              @for (p of alternatives(item.persona); track p.id) {
                <option [value]="p.id">{{ p.name }}</option>
              }</select
            ><span class="assignment-note"
              >Manual binding follows this thread in its workspace.</span
            >
          </div>
        </div>
        <div class="drawer-section recent">
          <div class="recent-heading">
            <div class="eyebrow">RECENT ACTIVITY</div>
            <span>{{ item.live?.history?.length ?? 0 }} EVENTS</span>
          </div>
          @for (e of item.live?.history ?? []; track $index) {
            <div class="event-row">
              <span class="event-dot" aria-hidden="true"></span
              ><span class="mono event-time">{{ e.ts | date: "HH:mm:ss" }}</span
              ><span class="event-summary">{{
                e.detail || e.current_task || e.summary || e.tool || e.status
              }}</span>
            </div>
          } @empty {
            <p>No recent events to show.</p>
          }
        </div>
      </aside>
    }
    <div class="sr-only" aria-live="polite" aria-atomic="true">
      {{ announcement() }}
    </div>
    <div [class]="errorAnnouncement() && stream.connected() ? 'error-toast' : 'sr-only'" aria-live="assertive" aria-atomic="true">
      {{ stream.connected() ? errorAnnouncement() : "Telemetry disconnected. Reconnecting." }}
    </div>
  `,
})
export class AppComponent implements OnInit {
  readonly store = inject(AgentStoreService);
  readonly stream = inject(AgentStreamService);
  private api = inject(RosterConfigService);
  readonly filters = [
    { id: "all", name: "All" },
    { id: "active", name: "Active" },
    { id: "readonly", name: "Read only" },
    { id: "stale", name: "Stale" },
  ];
  readonly filter = signal("all");
  readonly workspaceFilter = signal("all");
  readonly drawer = signal<{ persona: Persona; live?: Live } | null>(null);
  readonly drawerView = computed(() => {
    const item = this.drawer();
    if (!item?.live) return item;
    const latest = Object.values(this.store.live()).find((live) => live.runtime_id === item.live?.runtime_id && live.workspace === item.live?.workspace);
    return latest ? { persona: item.persona, live: latest } : item;
  });
  readonly busy = signal(false);
  readonly warning = signal("");
  readonly announcement = signal("");
  readonly errorAnnouncement = signal("");
  readonly selectedRuntime = signal<string | null>(null);
  private priorFocus: HTMLElement | null = null;
  private announcementTimer?: ReturnType<typeof setTimeout>;
  ngOnInit(): void {
    this.api.roster().subscribe({
      next: (r) => this.store.setRoster(r),
      error: () => this.errorAnnouncement.set("Could not load the roster."),
    });
    this.api.diagnostics().subscribe({
      next: (d) =>
        this.warning.set(
          d.warnings?.join(" · ") ||
            "Watching configured workspaces and waiting for activity.",
        ),
      error: () => this.warning.set("Diagnostics are unavailable."),
    });
    this.api
      .agents()
      .subscribe({ next: (a) => this.store.replaceLive(a), error: () => {} });
    this.stream.snapshotEvents.subscribe((a) => this.store.replaceLive(a));
    this.stream.rosterEvents.subscribe((r) => this.store.setRoster(r));
    this.stream.events.subscribe((a) => {
      this.store.merge(a);
      clearTimeout(this.announcementTimer);
      this.announcementTimer = setTimeout(
        () =>
          this.announcement.set(
            `${this.store.personas().find((p) => p.id === a.agent_id)?.name ?? "A character"} is ${a.status}. ${a.current_task}`,
          ),
        350,
      );
    });
    this.api.config().subscribe({
      next: (c) => {
        this.store.setHistoryCap(c.history_cap);
        if (c.replay)
          this.warning.set("Fixture replay is running on the local daemon.");
        this.stream.connect();
      },
      error: () => this.stream.connect(),
    });
  }
  workspaces(): string[] {
    return [
      ...new Set(Object.values(this.store.live()).map((a) => a.workspace)),
    ].sort();
  }
  count(id: string): number {
    const a = this.store.agents();
    if (id === "all") return a.length;
    if (id === "active")
      return a.filter(
        (x) => x.live && ["thinking", "tool"].includes(x.live.status),
      ).length;
    if (id === "readonly") return a.filter((x) => x.persona.read_only).length;
    return a.filter((x) => x.live?.status === "stale").length;
  }
  visible(): Array<{ persona: Persona; live?: Live }> {
    let a = this.store.agents();
    if (this.workspaceFilter() !== "all")
      a = a.filter(
        (x) => !x.live || x.live.workspace === this.workspaceFilter(),
      );
    const f = this.filter();
    if (f === "active")
      return a.filter(
        (x) => x.live && ["thinking", "tool"].includes(x.live.status),
      );
    if (f === "readonly") return a.filter((x) => x.persona.read_only);
    if (f === "stale") return a.filter((x) => x.live?.status === "stale");
    return a;
  }
  avatar(p: Persona): string {
    return p.avatar.startsWith("/")
      ? `${p.avatar}${p.avatar.includes("?") ? "&" : "?"}v=${p.avatar_version ?? ""}`
      : `/media/${encodeURIComponent(p.id)}?v=${p.avatar_version ?? ""}`;
  }
  icon(s: string): string {
    return (
      (
        {
          idle: "○",
          thinking: "◌",
          tool: "⌘",
          done: "✓",
          error: "!",
          stale: "◷",
        } as Record<string, string>
      )[s] ?? "○"
    );
  }
  alternatives(p: Persona): Persona[] {
    return this.store.personas().filter((x) => x.id !== p.id);
  }
  open(p: Persona, l: Live | undefined, e: Event): void {
    this.priorFocus = e.currentTarget as HTMLElement;
    this.store.select(p.id);
    this.drawer.set({ persona: p, live: l });
    this.selectedRuntime.set(l?.runtime_id ?? null);
    setTimeout(
      () => document.querySelector<HTMLElement>(".close-button")?.focus(),
      0,
    );
  }
  close(): void {
    this.drawer.set(null);
    this.store.select(null);
    this.selectedRuntime.set(null);
    setTimeout(() => this.priorFocus?.focus(), 0);
  }
  @HostListener("document:keydown.escape") escape(): void {
    if (this.drawer()) this.close();
  }
  @HostListener("document:keydown", ["$event"]) trapFocus(
    event: KeyboardEvent,
  ): void {
    if (event.key !== "Tab" || !this.drawer()) return;
    const dialog = document.querySelector<HTMLElement>(".drawer"),
      items = dialog?.querySelectorAll<HTMLElement>(
        'button:not([disabled]),select:not([disabled]),a[href],[tabindex]:not([tabindex="-1"])',
      );
    if (!items?.length) return;
    const first = items[0],
      last = items[items.length - 1];
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  }
  reload(): void {
    this.errorAnnouncement.set("");
    this.busy.set(true);
    this.api.reload().subscribe({
      next: (r) => {
        this.store.setRoster(r);
        this.busy.set(false);
        this.announcement.set("Roster reloaded.");
      },
      error: () => {
        this.busy.set(false);
        this.errorAnnouncement.set(
          "Roster reload failed. Check diagnostics and try again.",
        );
      },
    });
  }
  rebind(item: { persona: Persona; live?: Live }, id: string): void {
    this.errorAnnouncement.set("");
    if (!item.live) return;
    this.api.rebind(item.live, id).subscribe({
      next: (live) => {
        this.store.merge(live);
        const p = this.store.personas().find((x) => x.id === id);
        if (p) this.drawer.set({ persona: p, live });
        this.announcement.set(`Character reassigned to ${p?.name ?? id}.`);
      },
      error: () =>
        this.errorAnnouncement.set(
          "Character reassignment failed. The character may already be assigned.",
        ),
    });
  }
}
