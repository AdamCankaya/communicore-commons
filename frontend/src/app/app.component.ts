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
import { Live, Persona, Project, WorkspacesPayload } from "./models";
import { RosterPicker } from "./roster-picker";

@Component({
  selector: "cc-root",
  standalone: true,
  imports: [DatePipe, RosterPicker],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <header class="topbar">
      <a class="brand" href="/"
        ><span class="mark" aria-hidden="true"></span
        ><span>CommuniCore <b>Commons</b></span></a
      >
      <div class="top-meta">
        <span class="eyebrow">LOCAL AGENT TELEMETRY <span aria-hidden="true">/</span> MULTI PROJECT</span
        ><span class="connection" [class.offline]="!stream.connected()"
          ><i aria-hidden="true"></i
          >{{ stream.connected() ? "Connected" : "Disconnected" }}</span
        >
      </div>
    </header>
    <main id="main">
      <section class="intro">
        <div>
          <div class="eyebrow">COMMUNICORE <span aria-hidden="true">/</span> PROJECT ACTIVITY</div>
          <h1>The Commons</h1>
          <p class="lede">
            Follow your agents’ tasks and open a card to see recent activity.
          </p>
        </div>
        <div class="summary">
          <span class="summary-number">{{
            count("all").toString().padStart(2, "0")
          }}</span><span class="summary-label"
            >CHARACTERS<br />IN THE ROSTER</span
          >
        </div>
      </section>
      <section
        class="notice"
        [class.notice-error]="!stream.connected()"
        [class.notice-demo]="workspacePayload()?.replay"
        aria-label="Connection and diagnostics"
      >
        <span class="notice-symbol" aria-hidden="true">{{
          stream.connected() ? "◈" : "!"
        }}</span>
        <div class="notice-copy">
          @if (workspacePayload()?.replay) {
            <strong>Demo Mode · Simulated activity</strong>
            <span>Fictional agent activity is playing locally. {{ stream.connected() ? "Connected to the local demo." : "Disconnected from the local demo." }}</span>
          } @else if (workspacePayload()) {
            <strong>{{ stream.connected() ? "Live Mode · Connected" : "Live Mode · Disconnected" }}</strong>
            <span aria-live="polite">{{ warning() }}</span>
          } @else {
            <strong>Waiting for workspace information</strong>
          }
          @if (workspacePayload()?.replay) {
            <button class="connect-button" (click)="showConnectHelp.set(!showConnectHelp())">Connect My Agents</button>
          }
        </div>
        <cc-roster-picker />
        <button class="quiet-button" (click)="reload()" [disabled]="busy()">
          {{ busy() ? "Refreshing…" : "Reload roster" }}
          <span aria-hidden="true">↻</span>
        </button>
      </section>
      @if (workspacePayload()?.replay && showConnectHelp()) {
        <section class="connect-help" aria-label="Connect your agents">
          <button class="connect-help-close" (click)="showConnectHelp.set(false)" aria-label="Close connection instructions">×</button>
          <h2>Connect your agents</h2>
          <p>Stop Demo Mode from the terminal where it is running with <kbd>Ctrl+C</kbd>. Then start CommuniCore with <code>Start-CommuniCore.bat</code> on Windows or <code>sh start.sh</code> on macOS or Linux. Choose your Codex session and project folders during setup.</p>
          <p>Demo activity is simulated. Live Mode reads events from the sources you configure.</p>
        </section>
      }
      @if (workspacePayload()?.replay) {
        <section class="project-manager demo-project-note" aria-label="Demo project">
          <div class="project-heading">
            <div><div class="eyebrow">DEMO PROJECT</div><h2>Fictional activity</h2></div>
          </div>
          <p>This activity uses a fictional project and cannot monitor or change your real project folders. Choose <strong>Connect My Agents</strong> above to start live setup.</p>
        </section>
      } @else {
      <section class="project-manager" aria-labelledby="projects-title">
        <div class="project-heading">
          <div><div class="eyebrow">MONITORED PROJECTS</div><h2 id="projects-title">Workspace roster assignments</h2></div>
          <span>{{ projects().length }} {{ projects().length === 1 ? "project" : "projects" }} · {{ totalProjectActivity() }} active</span>
        </div>
        <form class="project-add" (submit)="addProject($event)">
          <label>Project folder path
            <input #projectPath type="text" required placeholder="C:\Projects\MyProject" aria-describedby="project-help" />
          </label>
          <label>Starting roster
            <select #projectRoster aria-label="Starting roster for new project">
              <option value="">Use session default</option>
              @for (choice of workspaceChoices(); track choice) { <option [value]="choice">{{ rosterName(choice) }}</option> }
            </select>
          </label>
          <button type="submit" [disabled]="projectBusy()">Add project</button>
        </form>
        <p id="project-help" class="project-help">Only folders you add here are monitored. Removing a project stops monitoring it and keeps its files intact.</p>
        <div class="project-list">
          @for (project of projects(); track project.id) {
            <div class="project-row">
              <button class="project-focus" (click)="selectProject(project)" [attr.aria-label]="'Show ' + project.label + ' workspace'">
                <b>{{ project.label }}</b><span>{{ project.active }} active · {{ project.available ? "watching" : "unavailable" }}</span>
              </button>
              <label [attr.for]="'project-roster-' + project.id">Roster</label>
              <select [id]="'project-roster-' + project.id" [attr.aria-label]="'Roster for ' + project.label" [value]="project.inherits ? '' : project.roster" (change)="chooseProjectRoster(project, $any($event.target).value)">
                <option value="">Use session default ({{ rosterName(workspacePayload()?.default_roster ?? "classic") }})</option>
                @for (choice of workspaceChoices(); track choice) { <option [value]="choice">{{ rosterName(choice) }}</option> }
              </select>
              <button class="remove-project" (click)="removeProject(project)" [disabled]="projectBusy()" [attr.aria-label]="'Stop monitoring ' + project.label">Remove</button>
            </div>
          } @empty { <p class="project-help">No project folders are configured yet.</p> }
        </div>
        <p class="sr-only" aria-live="polite">{{ projectMessage() }}</p>
        @if (projectError()) { <p role="alert" class="project-error">{{ projectError() }}</p> }
      </section>
      }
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
            @for (w of workspaceNames(); track w) {
              <option [value]="w">{{ w }} ({{ activeFor(w) }} active)</option>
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
          track entry.live ? entry.live.workspace + ":" + entry.live.runtime_id : "idle:" + entry.workspace + ":" + entry.persona.id;
          let i = $index
        ) {
          <article
            class="card"
            [class.card-selected]="selectedRuntime() === entry.live?.runtime_id"
            [style.--card-index]="i"
          >
            <button
              class="card-open"
              (click)="open(entry.persona, entry.live, $event, entry.workspace)"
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
                  entry.live?.workspace || entry.workspace || "Available"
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
            @if (item.live?.agent_nickname) { <span>CODEX NAME</span><b>{{ item.live?.agent_nickname }}</b> }
            @if (item.live?.agent_role) { <span>CODEX ROLE</span><b>{{ item.live?.agent_role }}</b> }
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
              @for (p of alternatives(item.persona, item.live?.workspace ?? item.workspace); track p.id) {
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
  readonly workspacePayload = signal<WorkspacesPayload | null>(null);
  readonly projectBusy = signal(false);
  readonly projectMessage = signal("");
  readonly projectError = signal("");
  readonly showConnectHelp = signal(false);
  readonly projects = computed(() => {
    const live = Object.values(this.store.live());
    return (this.workspacePayload()?.projects ?? []).map(project => ({
      ...project,
      active: live.filter(a => a.workspace === project.label && ["thinking", "tool"].includes(a.status)).length,
    }));
  });
  activeFor(label: string): number {
    return this.projects().find(p => p.label === label)?.active ?? 0;
  }
  readonly workspaceChoices = computed(() => this.workspacePayload()?.choices ?? ["classic", "pavilion", "basil"]);
  readonly totalProjectActivity = computed(() => this.projects().reduce((sum, p) => sum + p.active, 0));
  readonly drawer = signal<{ persona: Persona; live?: Live; workspace?: string } | null>(null);
  readonly drawerView = computed(() => {
    const item = this.drawer();
    if (!item) return null;
    const latest = item.live
      ? this.store.live()[item.live.workspace + ":" + item.live.runtime_id]
      : undefined;
    const id = latest?.agent_id ?? item.persona.id;
    const projectName = latest?.workspace ?? item.workspace;
    const scoped = projectName
      ? this.projects().find(p => p.label === projectName)?.personas
      : undefined;
    const persona = scoped?.find(p => p.id === id) ?? this.store.personas().find(p => p.id === id) ?? item.persona;
    return { persona, live: latest ?? item.live, workspace: projectName };
  });
  readonly busy = signal(false);
  readonly warning = signal("");
  readonly announcement = signal("");
  readonly errorAnnouncement = signal("");
  readonly selectedRuntime = signal<string | null>(null);
  private priorFocus: HTMLElement | null = null;
  private announcementTimer?: ReturnType<typeof setTimeout>;
  ngOnInit(): void {
    this.api.workspaces().subscribe({
      next: (value) => this.workspacePayload.set(value),
      error: () => {},
    });
    this.stream.workspaceEvents.subscribe(value => {
      this.workspacePayload.set(value);
      const has = (label: string) => value.projects.some(p => p.label === label);
      if (!has(this.workspaceFilter())) this.workspaceFilter.set("all");
      const open = this.drawer()?.workspace;
      if (open && !has(open)) this.close();
    });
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
            `${(this.projects().find(p => p.label === a.workspace)?.personas ?? this.store.personas()).find((p) => p.id === a.agent_id)?.name ?? "A character"} is ${a.status}. ${a.current_task}`,
          ),
        350,
      );
    });
    this.api.config().subscribe({
      next: (c) => {
        this.store.setHistoryCap(c.history_cap);
        this.stream.connect();
      },
      error: () => this.stream.connect(),
    });
  }
  workspaceNames(): string[] {
    return [...new Set([...this.projects().map(p => p.label), ...Object.values(this.store.live()).map(a => a.workspace)])].sort();
  }
  rosterName(id: string): string {
    return ({ classic: "Classic", pavilion: "Pavilion Crew", basil: "BASIL", custom: "Custom" } as Record<string, string>)[id] ?? id;
  }
  count(id: string): number {
    const a = this.rows();
    if (id === "all") return a.length;
    if (id === "active")
      return a.filter(
        (x) => x.live && ["thinking", "tool"].includes(x.live.status),
      ).length;
    if (id === "readonly") return a.filter((x) => x.persona.read_only).length;
    return a.filter((x) => x.live?.status === "stale").length;
  }
  readonly rows = computed(() => {
    const payload = this.workspacePayload();
    let a: Array<{ persona: Persona; live?: Live; workspace?: string }>;
    if (Array.isArray(payload?.projects)) {
      const allLive = Object.values(this.store.live());
      a = payload.projects.flatMap(project => {
        if (this.workspaceFilter() !== "all" && this.workspaceFilter() !== project.label) return [];
        const known = new Set(project.personas.map(p => p.id));
        const rows = project.personas.map(persona => ({
          persona,
          workspace: project.label,
          live: allLive.find(item => item.workspace === project.label && item.agent_id === persona.id),
        }));
        const overflow = allLive.filter(item => item.workspace === project.label && !known.has(item.agent_id)).map(item => ({
          persona: { id: item.agent_id, name: item.agent_nickname || ("Worker " + item.agent_id), avatar: "/media/" + encodeURIComponent(item.agent_id), personality: "Unmapped runtime worker", background: "This worker has no roster assignment yet.", role_tags: [item.agent_role || "OVERFLOW"] },
          live: item, workspace: project.label,
        }));
        return [...rows, ...overflow];
      });
    } else {
      a = this.store.agents();
      if (this.workspaceFilter() !== "all") a = a.filter(x => !x.live || x.live.workspace === this.workspaceFilter());
    }
    return a;
  });
  visible(): Array<{ persona: Persona; live?: Live; workspace?: string }> {
    const a = this.rows();
    const f = this.filter();
    if (f === "active")
      return a.filter(
        (x) => x.live && ["thinking", "tool"].includes(x.live.status),
      );
    if (f === "readonly") return a.filter((x) => x.persona.read_only);
    if (f === "stale") return a.filter((x) => x.live?.status === "stale");
    return a;
  }
  selectProject(project: Project): void { this.workspaceFilter.set(project.label); }
  addProject(event: Event): void {
    event.preventDefault();
    const form = event.currentTarget as HTMLFormElement;
    const path = (form.querySelector('input[type="text"]') as HTMLInputElement).value.trim();
    const roster = (form.querySelector("select") as HTMLSelectElement).value;
    if (!path || this.projectBusy()) return;
    this.projectBusy.set(true); this.projectError.set("");
    this.api.addWorkspace(path, roster).subscribe({
      next: payload => { this.workspacePayload.set(payload); this.projectBusy.set(false); form.reset(); this.projectMessage.set("Project added to monitored workspaces."); },
      error: () => { this.projectBusy.set(false); this.projectError.set("Could not add this project. Confirm the folder exists and is accessible."); },
    });
  }
  chooseProjectRoster(project: Project, roster: string): void {
    this.projectError.set("");
    this.api.setWorkspaceRoster(project.id, roster).subscribe({
      next: payload => { this.workspacePayload.set(payload); this.projectMessage.set(project.label + " roster preference saved."); },
      error: () => this.projectError.set("Could not save this project's roster preference."),
    });
  }
  removeProject(project: Project): void {
    if (this.projectBusy()) return;
    if (!window.confirm("Stop monitoring " + project.label + "? Its files will remain untouched.")) return;
    this.projectBusy.set(true); this.projectError.set("");
    this.api.removeWorkspace(project.id).subscribe({
      next: payload => { this.workspacePayload.set(payload); this.projectBusy.set(false); if (this.workspaceFilter() === project.label) this.workspaceFilter.set("all"); this.projectMessage.set(project.label + " removed from monitoring."); },
      error: () => { this.projectBusy.set(false); this.projectError.set("Could not remove this project from monitoring."); },
    });
  }
  avatar(p: Persona): string {
    if (p.avatar_sprite) return p.avatar_sprite;
    if (p.avatar_url) return p.avatar_url;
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
  alternatives(p: Persona, workspace?: string): Persona[] {
    const people = workspace ? this.projects().find(x => x.label === workspace)?.personas : undefined;
    return (people ?? this.store.personas()).filter((x) => x.id !== p.id);
  }
  open(p: Persona, l: Live | undefined, e: Event, workspace?: string): void {
    this.priorFocus = e.currentTarget as HTMLElement;
    this.store.select(p.id);
    this.drawer.set({ persona: p, live: l, workspace });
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
