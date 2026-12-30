import { projectDisplayName } from "./project-label";
import {
  ChangeDetectionStrategy,
  Component,
  HostListener,
  viewChild,
  OnInit,
  computed,
  inject,
  signal,
} from "@angular/core";
import { DatePipe, NgTemplateOutlet } from "@angular/common";
import {
  AgentStoreService,
  AgentStreamService,
  RosterConfigService,
} from "./services";
import { Live, Persona, Project, ProjectGuide, WorkspacesPayload, statusLabel } from "./models";
import { AgentVisibilityComponent, AgentVisibilityService } from "./agent-visibility";
import { CharacterLibraryComponent } from "./character-library";
import { AnimatedAvatarComponent } from "./animated-avatar";
import { MotionPickerComponent, MotionPreference } from "./motion-preference";

@Component({
  selector: "cc-root",
  standalone: true,
  imports: [DatePipe, NgTemplateOutlet, CharacterLibraryComponent, AgentVisibilityComponent, AnimatedAvatarComponent, MotionPickerComponent],
  host: { "[class.motion-off]": "motion.effective() === 'off'" },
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
            rows().length.toString().padStart(2, "0")
          }}</span><span class="summary-label"
            >{{ hasLiveProjects() ? "AGENTS" : "CHARACTERS" }}<br />{{ hasLiveProjects() ? "ON DISPLAY" : "IN THE DEMO" }}</span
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
            <strong>Waiting for project information</strong>
          }
          @if (workspacePayload()?.replay) {
            <button class="connect-button" (click)="showConnectHelp.set(!showConnectHelp())">Connect My Agents</button>
          }
        </div>
        <app-motion-picker />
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
          <div><div class="eyebrow">MONITORED PROJECTS</div><h2 id="projects-title">Project settings</h2></div>
          <span>{{ projects().length }} {{ projects().length === 1 ? "project" : "projects" }} · {{ totalProjectActivity() }} active</span>
          <button class="project-collapse" type="button" aria-controls="project-settings"
            [attr.aria-expanded]="!projectsCollapsed()"
            [attr.aria-label]="projectsCollapsed() ? 'Show project settings' : 'Hide project settings'"
            (click)="projectsCollapsed.set(!projectsCollapsed())">
            <span aria-hidden="true">{{ projectsCollapsed() ? "[+]" : "[−]" }}</span>
          </button>
        </div>
        <div id="project-settings" [hidden]="projectsCollapsed()">
        <form class="project-add" (submit)="addProject($event)">
          <div class="project-directory">
            <label for="project-path">Project folder path</label>
            <div class="project-path-row">
              <input #projectPath id="project-path" type="text" required placeholder="C:\Projects\MyProject"
                [readOnly]="projectBusy()" aria-describedby="project-help" />
              <button type="button" class="project-browse" [disabled]="projectBusy()"
                (click)="browseProject(projectPath)">Browse</button>
            </div>
          </div>
          <label>Assign team (optional)
            <select aria-label="Team for new project">
              <option value="">No team</option>
              @for (team of library().teams; track team.id) { <option [value]="team.id">{{ team.name }}</option> }
            </select>
          </label>
          <button type="submit" [disabled]="projectBusy()">Add project</button>
        </form>
        <p id="project-help" class="project-help">Only folders you add here are monitored. If a folder contains <code>AGENTS.md</code> or <code>agents.md</code>, CommuniCore maps its documented character roles, personalities, and matching teams automatically. Removing a project stops monitoring it and keeps its files intact.</p>
        <div class="project-list">
          @for (project of projects(); track project.id) {
            <div class="project-row">
              <button class="project-focus" [title]="project.label" (click)="selectProject(project)">
                <b>{{ projectName(project.label) }}</b><span>{{ project.detected }} detected &middot; {{ project.matched }} matched &middot; {{ project.active }} active · {{ project.available ? "watching" : "unavailable" }}</span>
                @if (project.guide; as guide) {
                  <small class="project-guide-badge" [class.project-guide-error]="!!guide.error" [attr.title]="guideTooltip(guide)">{{ guideLabel(guide) }}</small>
                }
              </button>
              <div class="team-chips">
                @for (team of library().teams; track team.id) {
                  @if (project.teams?.includes(team.id)) {
                    <button type="button" [disabled]="projectBusy()" (click)="toggleTeam(project, team.id)"
                      [attr.aria-label]="'Remove ' + team.name + ' from ' + projectName(project.label)">{{ team.name }} &#215;</button>
                  }
                }
              </div>
              <select [attr.aria-label]="'Add team to ' + projectName(project.label)" [disabled]="projectBusy()"
                (change)="toggleTeam(project, $any($event.target).value); $any($event.target).value = ''">
                <option value="">+ Add team</option>
                @for (team of library().teams; track team.id) {
                  @if (!project.teams?.includes(team.id)) { <option [value]="team.id">{{ team.name }}</option> }
                }
              </select>
              <button class="remove-project" (click)="removeProject(project)" [disabled]="projectBusy()" [attr.aria-label]="'Remove ' + projectName(project.label)">Remove</button>
            </div>
          } @empty { <p class="project-help">No project folders are configured yet.</p> }
        </div>
        <p class="sr-only" aria-live="polite">{{ projectMessage() }}</p>
        @if (projectError()) { <p role="alert" class="project-error">{{ projectError() }}</p> }
        </div>
      </section>
      }
      <nav class="filters" aria-label="Project and agent controls">
        <label class="workspace-select"
          >PROJECT
          <select
            aria-label="Filter by project"
            [attr.title]="workspaceFilter() === 'all' ? null : workspaceFilter()"
            [value]="workspaceFilter()"
            (change)="workspaceFilter.set($any($event.target).value)"
          >
            <option value="all">All projects</option>
            @for (w of workspaceNames(); track w) {
              <option [value]="w" [title]="w">{{ projectName(w) }} ({{ activeFor(w) }} active)</option>
            }
          </select></label
        >
        @if (hasLiveProjects()) {
          <cc-agent-visibility [projects]="projects()" [agents]="allAgents()" [projectFilter]="workspaceFilter()" />
        }
        <button class="quiet-button library-toggle" type="button" (click)="openLibrary($event)">Character Library</button>
      </nav>
      @if (libraryOpen()) {
        <cc-character-library [library]="library()" [projects]="projects()" [agents]="allAgents()"
          [error]="libraryError()" (close)="closeLibrary()" (save)="saveLibrary($event)" />
      }
      <ng-template #agentCard let-entry let-i="index">
        @let projectLabel = entry.live?.workspace || entry.workspace;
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
            <app-animated-avatar
              [src]="avatar(entry.persona)"
              [identity]="projectLabel + ':' + (entry.live?.runtime_id ?? entry.persona.id)"
              [characterId]="entry.persona.id"
              [preset]="entry.persona.animation?.preset"
              [overrides]="entry.persona.animation?.overrides"
              [status]="entry.live?.status"
            />
            <span class="card-top">
              <span class="card-name">{{ entry.persona.name }}</span>
              @if (agentBadge(entry.live); as badge) {
                <span class="role">{{ badge }}</span>
              }
            </span>
            @if (hasLiveProjects() && entry.live) {
              @let identity = conversationName(entry.live);
              @if (identity !== entry.persona.name) {
                <span class="agent-identity">{{ identity }}</span>
              }
            }
            @if (entry.persona.guide_role) {
              <span class="guide-role">{{ entry.persona.guide_role }}</span>
            }
            @if (entry.live?.ambiguous || entry.live?.review_assignment) { <span class="assignment-note">Match needs review</span> }
            <span class="state-line"
              ><span class="state-icon" aria-hidden="true"
                ><svg viewBox="0 0 16 16">
                  @switch (displayStatus(entry.live)) {
                    @case ("done") { <path d="M2 8l4 4 8-9"/> }
                    @case ("error") { <path d="M8 2v7m0 3v1"/> }
                    @case ("thinking") { <path d="M2 8h1m4 0h1m4 0h1"/> }
                    @case ("tool") { <path d="M5 4L1 8l4 4m6-8 4 4-4 4M9 2 7 14"/> }
                    @default { <circle cx="8" cy="8" r="4"/> }
                  }</svg></span
              >{{ statusLabel(displayStatus(entry.live)) }}</span
            ><span class="task">{{
              displayStatus(entry.live) === "idle" ? "Waiting for activity" : entry.live?.current_task || "Waiting for the next turn"
            }}</span
            ><span class="card-foot"
              ><span class="workspace" [attr.title]="projectLabel">{{ projectLabel ? projectName(projectLabel) : "Available" }}</span
              ><span class="turns"
                >{{ entry.live?.turn_count ?? 0 }} {{ entry.live?.turn_count === 1 ? "turn" : "turns" }}</span
              ></span
            >
          </button>
        </article>
      </ng-template>
      @if (hasLiveProjects() && workspaceFilter() === "all") {
        <section class="project-cards" aria-label="Projects overview" aria-describedby="project-cards-help">
          @for (project of projects(); track project.id) {
            @let entries = projectEntries(project);
            @let preview = entries.slice(0, PROJECT_PREVIEW_LIMIT);
            @let moreCount = entries.length - preview.length;
            @let hiddenWorkers = hiddenWorkerCount(project);
            @let expanded = isProjectExpanded(project);
            <article class="project-card" [class.project-card-expanded]="expanded">
              <button
                type="button"
                class="project-card-toggle"
                [attr.aria-expanded]="expanded"
                [attr.aria-controls]="panelId(project.id)"
                (click)="toggleProjectCard(project)"
              >
                <span class="project-card-head">
                  <span class="project-card-identity">
                    <span class="project-card-name" [attr.title]="project.label">{{ projectName(project.label) }}</span>
                    <span class="project-card-meta">
                      <span class="project-card-team">{{ teamNames(project) }}</span>
                      @if (!project.available) {
                        <span class="project-card-unavailable">Unavailable</span>
                      }
                      @if (project.guide; as guide) {
                        <span class="project-guide-badge" [class.project-guide-error]="!!guide.error" [attr.title]="guideTooltip(guide)">{{ guideLabel(guide) }}</span>
                      }
                    </span>
                  </span>
                  <span class="project-card-summary">
                    <span class="project-card-active" [class.is-active]="project.active > 0">
                      {{ project.active > 0 ? project.active + " active" : "Idle" }}
                    </span>
                    <span class="project-card-count">
                      {{ entries.length }} {{ entries.length === 1 ? "agent" : "agents" }}
                    </span>
                    <span class="project-card-chevron" aria-hidden="true">{{ expanded ? "−" : "+" }}</span>
                  </span>
                </span>
                @if (!expanded) {
                  <span class="project-card-preview">
                    @for (entry of preview; track entry.live ? entry.live.workspace + ":" + entry.live.runtime_id : entry.persona.id) {
                      <span class="preview-chip" [attr.data-status]="displayStatus(entry.live)">
                        <img class="preview-avatar" [src]="avatar(entry.persona)" alt="" />
                        <span class="preview-text">
                          <span class="preview-name">{{ entry.persona.name }}</span>
                          <span class="preview-status">{{ statusLabel(displayStatus(entry.live)) }}</span>
                        </span>
                      </span>
                    } @empty {
                      <span class="preview-empty">Idle · No detected conversations yet</span>
                    }
                    @if (moreCount > 0) {
                      <span class="preview-more">+{{ moreCount }} more</span>
                    }
                    @if (hiddenWorkers > 0) {
                      <span class="preview-more preview-workers">+{{ hiddenWorkers }} {{ hiddenWorkers === 1 ? "worker" : "workers" }}</span>
                    }
                  </span>
                }
              </button>
              <div class="project-card-panel" [id]="panelId(project.id)" [hidden]="!expanded">
                <div class="project-card-panel-head">
                  <span class="project-card-panel-note">
                    {{ project.detected }} detected · {{ project.matched }} matched · {{ project.active }} active
                    @if (hiddenWorkers > 0) {
                      · {{ hiddenWorkers }} background {{ hiddenWorkers === 1 ? "worker" : "workers" }} hidden (choose All activity in Manage Agents to show)
                    }
                  </span>
                  <button
                    type="button"
                    class="quiet-button project-card-focus-btn"
                    [attr.aria-label]="'Focus project ' + projectName(project.label)"
                    (click)="selectProject(project)"
                  >Focus project</button>
                </div>
                <div class="roster" role="group" [attr.aria-label]="projectName(project.label) + ' agents'">
                  @for (
                    entry of entries;
                    track entry.live ? entry.live.workspace + ":" + entry.live.runtime_id : "idle:" + entry.workspace + ":" + entry.persona.id;
                    let i = $index
                  ) {
                    <ng-container *ngTemplateOutlet="agentCard; context: { $implicit: entry, index: i }"></ng-container>
                  } @empty {
                    <div class="project-card-empty">
                      <p>Idle — no visible agents in this project yet.</p>
                    </div>
                  }
                </div>
              </div>
            </article>
          } @empty {
            <div class="empty">
              <span class="empty-icon" aria-hidden="true">◎</span>
              <h2>No projects monitored yet</h2>
              <p>Add a project folder under Project settings to start watching your agents.</p>
            </div>
          }
        </section>
        <p class="sr-only" id="project-cards-help">
          Select a project card to expand or collapse its roster and live agents. Multiple projects can stay expanded at once.
        </p>
      } @else {
        <section
          class="roster"
          aria-label="Character roster"
          aria-describedby="roster-help"
        >
          @for (
            entry of rows();
            track entry.live ? entry.live.workspace + ":" + entry.live.runtime_id : "idle:" + entry.workspace + ":" + entry.persona.id;
            let i = $index
          ) {
            <ng-container *ngTemplateOutlet="agentCard; context: { $implicit: entry, index: i }"></ng-container>
          } @empty {
            <div class="empty">
              <span class="empty-icon" aria-hidden="true">◎</span>
              <h2>No agents to show</h2>
              @if (hasLiveProjects()) {
                <p>Start a conversation in a monitored project or choose which agents to show in Manage Agents.</p>
              } @else {
                <p>Waiting for the dashboard to load.</p>
              }
            </div>
          }
        </section>
        <p class="sr-only" id="roster-help">
          Select a character card to open their details. Each card is available in
          the tab order.
        </p>
      }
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
            <span class="eyebrow">{{ workspacePayload()?.replay ? "CHARACTER PROFILE" : "LIVE AGENT" }}</span>
            <h2 id="drawer-title">{{ item.persona.name }}</h2>
            @if (workspacePayload()?.replay && item.persona.role_tags.length) {
              <span class="role">Specialties · {{ item.persona.role_tags.join(" · ") }}</span>
            }
          </div>
        </div>
        @if (workspacePayload()?.replay) {
          <div class="drawer-section">
            <div class="eyebrow">PERSONALITY</div>
            <p>{{ item.persona.personality || "No personality added." }}</p>
          </div>
          <div class="drawer-section">
            <div class="eyebrow">BACKSTORY</div>
            <p>{{ item.persona.background || "No backstory added." }}</p>
          </div>
        } @else {
          @if (item.persona.guide_source || item.persona.guide_role) {
            <div class="drawer-section">
              <div class="eyebrow">PROJECT GUIDE <span>· {{ item.persona.guide_source || "AGENTS.md" }}</span></div>
              @if (item.persona.guide_role) { <p>Role · {{ item.persona.guide_role }}</p> }
              @if (item.persona.role_tags.length) { <p>Specialties · {{ item.persona.role_tags.join(" · ") }}</p> }
              @if (item.persona.personality) { <p>Personality · {{ item.persona.personality }}</p> }
              @if (item.persona.background) { <p>Background · {{ item.persona.background }}</p> }
            </div>
          }
          <div class="drawer-section">
            <div class="eyebrow">AGENT CAPABILITIES</div>
            <p>Codex role · {{ codexRoleLabel(item) }}</p>
            <p>File access · {{ fileAccessLabel(item.live) }}</p>
            @if (item.live?.model) { <p>Model · {{ item.live?.model }}</p> }
            <p>Recently used tools · {{ item.tools || "None observed" }}</p>
          </div>
          <div class="drawer-section">
            <div class="eyebrow">INFERRED FROM FIRST PROMPT</div>
            @if (item.live?.prompt_profile; as profile) {
              @if (profile.roles?.length) { <p>Requested role · {{ profile.roles?.join(" · ") }}</p> }
              @if (profile.specialties?.length) { <p>Specialties · {{ profile.specialties?.join(" · ") }}</p> }
              @if (profile.characteristics?.length) { <p>Traits · {{ profile.characteristics?.join(" · ") }}</p> }
            } @else {
              <p>No role or specialties identified.</p>
            }
          </div>
        }
        <div class="drawer-section">
          <div class="eyebrow">CURRENT TASK</div>
          <p>{{ displayStatus(item.live) === "idle" ? "Waiting for activity" : item.live?.current_task || "Waiting for the next turn." }}</p>
        </div>
        <div class="drawer-section runtime">
          <div class="eyebrow">CURRENT PRESENCE</div>
          <div class="runtime-grid">
            @if (item.live?.thread_title) { <span>CONVERSATION</span><b>{{ item.live?.thread_title }}</b> }
            <span>STATUS</span><b>{{ statusLabel(displayStatus(item.live)) }}</b
            ><span>PROJECT</span
            ><b [attr.title]="item.workspace">{{ item.workspace ? projectName(item.workspace) : "Available" }}</b
            ><span>THREAD</span
            ><b class="mono">{{
              item.live?.runtime_id ?? "No active thread"
            }}</b
            ><span>TURN COUNT</span><b>{{ item.live?.turn_count ?? 0 }}</b>
            @if (item.live?.agent_nickname) { <span>CODEX NAME</span><b>{{ item.live?.agent_nickname }}</b> }
            @if (workspacePayload()?.replay && item.live?.read_only === true) { <span>PERMISSIONS</span><b>READ ONLY</b> }
            @if (workspacePayload()?.replay && item.live?.agent_role) { <span>CODEX ROLE</span><b>{{ item.live?.agent_role }}</b> }
          </div>
        </div>
        <div class="drawer-section">
          <div class="eyebrow">ASSIGN A CHARACTER</div>
          @if (item.live; as agent) {
            <p class="assignment-note">Saved for this agent in <span [attr.title]="agent.workspace">{{ projectName(agent.workspace) }}</span>.</p>
            @if (agent.review_assignment) {
              <p class="assignment-note">The old settings saved a slot without its theme. Confirm this character or choose another.</p>
              <button type="button" class="quiet-button" (click)="rebind(item, agent.agent_id)">Keep {{ item.persona.name }}</button>
            }
            @if (agent.ambiguous) {
              <p class="binding-error">Multiple matches or the character is already in use. Choose a character below.</p>
            }
            <div class="assign-row">
              <input type="search" aria-label="Search available characters" placeholder="Find a character"
                [value]="pickerSearch()" (input)="pickerSearch.set($any($event.target).value)" />
              <select aria-label="Character theme" [value]="pickerTheme()" (change)="pickerTheme.set($any($event.target).value)">
                <option value="">All themes</option>
                @for (theme of pickerThemes(); track theme) { <option [value]="theme">{{ theme }}</option> }
              </select>
            </div>
            <div class="portrait-picker">
              @for (person of pickerChoices(); track person.id) {
                <button type="button" [title]="assignmentLabel(person, agent.workspace)"
                  [attr.aria-label]="'Assign ' + person.name + ' from ' + (person.theme || 'Custom')"
                  (click)="rebind(item, person.id)">
                  <img [src]="avatar(person)" alt="" /><span>{{ person.name }}</span>
                  <small>{{ person.theme }}</small>
                </button>
              } @empty { <p>No available characters match.</p> }
            </div>
            @if (!workspacePayload()?.replay) {
              <button type="button" class="quiet-button automatic-binding" (click)="rebind(item, '')">Reset to automatic</button>
            }
          } @else {
            <p class="assignment-note">Choose an agent with activity to assign a character.</p>
          }
          @if (bindingError()) { <p class="binding-error" role="alert">{{ bindingError() }}</p> }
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
                e.detail || e.current_task || e.summary || e.tool || statusLabel(e.status ?? "")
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
  protected readonly motion = inject(MotionPreference);
  readonly statusLabel = statusLabel;
  readonly store = inject(AgentStoreService);
  readonly stream = inject(AgentStreamService);
  private api = inject(RosterConfigService);
  private readonly visibility = inject(AgentVisibilityService);
  readonly allAgents = computed(() => Object.values(this.store.live()));
  readonly bindingError = signal("");
  readonly libraryOpen = signal(false);
  readonly libraryEditor = viewChild(CharacterLibraryComponent);
  readonly libraryError = signal("");
  private savingLibrary = false;

  openLibrary(event: Event): void {
    this.priorFocus = event.currentTarget as HTMLElement;
    this.libraryError.set("");
    this.libraryOpen.set(true);
    setTimeout(() => document.querySelector<HTMLElement>("cc-character-library button")?.focus());
  }
  closeLibrary(): void {
    this.libraryOpen.set(false);
    this.priorFocus?.focus();
  }
  saveLibrary(data: Record<string, unknown>): void {
    if (this.savingLibrary) return;
    this.savingLibrary = true;
    this.libraryError.set("");
    this.api.saveLibrary(data).subscribe({
      next: payload => {
        this.savingLibrary = false;
        this.workspacePayload.set(payload);
        this.libraryEditor()?.completeSave();
        this.announcement.set("Character Library updated.");
      },
      error: () => {
        this.savingLibrary = false;
        this.libraryError.set("Could not save. Check the name, members and portrait. Use PNG or JPEG up to 2 MiB.");
      },
    });
  }
  readonly workspaceFilter = signal("all");
  readonly workspacePayload = signal<WorkspacesPayload | null>(null);
  readonly projectBusy = signal(false);
  readonly projectMessage = signal("");
  readonly projectError = signal("");
  readonly PROJECT_PREVIEW_LIMIT = 4;
  private readonly expandedProjects = signal<Record<string, boolean>>({});
  readonly projectsCollapsed = signal(false);
  readonly showConnectHelp = signal(false);
  readonly projects = computed(() => {
    const live = Object.values(this.store.live());
    return (this.workspacePayload()?.projects ?? []).map(project => {
      const agents = live.filter(a => a.workspace === project.label && this.visibility.visible(a, project));
      const ids = new Set(project.personas.map(p => p.id));
      return { ...project, detected: agents.length, matched: agents.filter(a => ids.has(a.agent_id)).length,
        active: agents.filter(a => ["thinking", "tool"].includes(a.status)).length };
    });
  });
  activeFor(label: string): number {
    return this.projects().find(p => p.label === label)?.active ?? 0;
  }
  readonly library = computed(() => this.workspacePayload()?.library ?? {characters: this.store.personas(), teams: []});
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
    const live = latest ?? item.live;
    const tools = new Set(live?.history?.map(event => event.tool).filter(Boolean).reverse());
    return { persona, live, workspace: projectName, tools: [...tools].slice(0, 6).join(" · ") };
  });
  readonly pickerSearch = signal("");
  readonly pickerTheme = signal("");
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
            "Monitoring your projects.",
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
      if (!this.rows().some(x => x.live?.workspace === a.workspace && x.live.runtime_id === a.runtime_id)) return;
      clearTimeout(this.announcementTimer);
      this.announcementTimer = setTimeout(
        () =>
          this.announcement.set(
            `${(this.projects().find(p => p.label === a.workspace)?.personas ?? this.store.personas()).find((p) => p.id === a.agent_id)?.name ?? "A character"} is ${statusLabel(this.displayStatus(a))}. ${a.status === "stale" ? "" : a.current_task}`,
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
  projectName(label: string): string {
    return projectDisplayName(label, this.projects());
  }
  guideLabel(guide: ProjectGuide): string {
    if (guide.error) return `${guide.filename} · unreadable`;
    return `${guide.filename} · ${guide.matched_count ?? 0}/${guide.entries_found ?? 0} mapped`;
  }
  guideTooltip(guide: ProjectGuide): string {
    if (guide.error) return guide.error;
    const sources = guide.sources?.length ? `Sources: ${guide.sources.join(", ")}` : "";
    if (guide.unmatched_names?.length) {
      const unmatched = `Unmatched in ${guide.filename}: ${guide.unmatched_names.join(", ")}`;
      return sources ? `${unmatched} · ${sources}` : unmatched;
    }
    const base = `Mapped ${guide.matched_count ?? 0} ${guide.matched_count === 1 ? "character" : "characters"} from ${guide.filename}`;
    return sources ? `${base} · ${sources}` : base;
  }
  workspaceNames(): string[] {
    return this.projects().map(p => p.label).sort();
  }
  displayStatus(agent?: Live): string {
    return !agent || agent.status === "stale" ? "idle" : agent.status;
  }
  agentBadge(agent?: Live): string {
    if (agent?.read_only === true) return "READ ONLY";
    const role = agent?.agent_role?.trim() ?? "";
    // A role name alone cannot establish sandbox permissions.
    return /^read[\s_-]*only$/i.test(role) ? "" : role;
  }

  codexRoleLabel(item: { persona: Persona; live?: Live }): string {
    const live = item.live;
    if (live?.agent_role) return live.agent_role;
    if (live?.is_subagent) return "Subagent (role not reported)";
    const inferred = live?.prompt_profile?.roles?.[0];
    if (inferred) return `${inferred} (inferred from prompt)`;
    if (item.persona.guide_role) {
      return `Top-level session · ${item.persona.guide_role} (from ${item.persona.guide_source || "AGENTS.md"})`;
    }
    if (live) {
      return live.session_source ? `Top-level ${live.session_source} session` : "Top-level conversation";
    }
    return "Not reported";
  }

  fileAccessLabel(live?: Live): string {
    let base: string;
    if (live?.read_only === true) {
      base = "READ ONLY";
    } else if (live?.read_only === false) {
      base = live.sandbox_mode === "danger-full-access" ? "Full access sandbox" : "Writable sandbox";
    } else if (live?.sandbox_mode) {
      base = live.sandbox_mode;
    } else {
      const sawEditTool = live?.history?.some(event =>
        !!event.tool && /^(?:apply_patch|write_file|edit_file|replace_in_file|create_file|delete_file)$/i.test(event.tool),
      );
      base = sawEditTool ? "Not reported (edit tool observed)" : "Not reported by session";
    }
    const extras: string[] = [];
    if (typeof live?.network_access === "boolean") {
      extras.push(live.network_access ? "network on" : "network off");
    }
    if (live?.approval_policy) {
      extras.push(`approval: ${live.approval_policy}`);
    }
    return extras.length ? `${base} · ${extras.join(" · ")}` : base;
  }

  conversationName(agent: Live): string {
    return agent.thread_title || agent.agent_nickname ||
      (agent.is_subagent ? "Worker " : "Conversation ") + agent.runtime_id.slice(-8);
  }
  unassigned(item: Live): Persona {
    return {
      id: item.agent_id,
      name: item.agent_nickname || this.conversationName(item),
      avatar: "/media/" + encodeURIComponent(item.agent_id),
      personality: "Unassigned agent",
      background: "Choose a character below or use a matching team alias.",
      role_tags: [],
    };
  }
  readonly rows = computed(() => {
    const payload = this.workspacePayload();
    let a: Array<{ persona: Persona; live?: Live; workspace?: string }>;
    if (Array.isArray(payload?.projects)) {
      const allLive = Object.values(this.store.live());
      a = payload.projects.flatMap(project => {
        if (this.workspaceFilter() !== "all" && this.workspaceFilter() !== project.label) return [];
        if (!payload.replay) {
          return allLive.filter(item => item.workspace === project.label && this.visibility.visible(item, project)).map(item => ({
            persona: project.personas.find(person => person.id === item.agent_id) ?? this.unassigned(item),
            live: item,
            workspace: project.label,
          }));
        }
        const known = new Set(project.personas.map(p => p.id));
        const demoIds = payload.library?.teams.find(team => team.id === project.roster)?.members.map(member => member.id);
        const rows = project.personas.filter(person => !demoIds || demoIds.includes(person.id) ||
          allLive.some(agent => agent.workspace === project.label && agent.agent_id === person.id)).map(persona => ({
          persona,
          workspace: project.label,
          live: allLive.find(item => item.workspace === project.label && item.agent_id === persona.id),
        }));
        const overflow = allLive.filter(item => item.workspace === project.label && !known.has(item.agent_id)).map(item => ({
          persona: { id: item.agent_id, name: item.agent_nickname || ("Worker " + item.agent_id), avatar: "/media/" + encodeURIComponent(item.agent_id), personality: "Unmapped runtime worker", background: "This worker has no roster assignment yet.", role_tags: [] },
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
  hasLiveProjects(): boolean {
    return Array.isArray(this.workspacePayload()?.projects) && !this.workspacePayload()?.replay;
  }
  projectEntries(project: Project): Array<{ persona: Persona; live?: Live; workspace?: string }> {
    const allLive = Object.values(this.store.live());
    return allLive
      .filter(item => item.workspace === project.label && this.visibility.visible(item, project))
      .map(item => ({
        persona: project.personas.find(person => person.id === item.agent_id) ?? this.unassigned(item),
        live: item,
        workspace: project.label,
      }));
  }
  hiddenWorkerCount(project: Project): number {
    if (this.visibility.mode(project.id) === "all") return 0;
    return Object.values(this.store.live()).filter(
      item => item.workspace === project.label && item.is_subagent && !this.visibility.visible(item, project),
    ).length;
  }
  teamNames(project: Project): string {
    if (Array.isArray(project.teams)) {
      if (!project.teams.length) return "No team";
      const names = project.teams
        .map(id => this.library().teams.find(team => team.id === id)?.name ?? id)
        .filter(Boolean);
      return names.length ? names.join(" · ") : "No team";
    }
    if (project.roster) {
      const team = this.library().teams.find(t => t.id === project.roster);
      return team?.name ?? project.roster;
    }
    return "No team";
  }
  isProjectExpanded(project: Project): boolean {
    const override = this.expandedProjects()[project.id];
    if (override !== undefined) return override;
    return this.projects().length <= 1;
  }
  toggleProjectCard(project: Project): void {
    const next = !this.isProjectExpanded(project);
    this.expandedProjects.update(current => ({ ...current, [project.id]: next }));
  }
  panelId(projectId: string): string {
    return "project-panel-" + projectId.replace(/[^a-zA-Z0-9_-]/g, "-");
  }
  selectProject(project: Project): void { this.workspaceFilter.set(project.label); }
  browseProject(input: HTMLInputElement): void {
    if (this.projectBusy() || this.workspacePayload()?.replay) return;
    this.projectBusy.set(true);
    this.projectError.set("");
    this.projectMessage.set("Opening the project folder picker.");
    this.api.browseWorkspace().subscribe({
      next: ({ path }) => {
        this.projectBusy.set(false);
        if (path) input.value = path;
        this.projectMessage.set(path ? "Folder selected. Choose Add project to start monitoring." : "Folder selection cancelled.");
        input.focus();
      },
      error: error => {
        this.projectBusy.set(false);
        this.projectMessage.set("");
        const detail = typeof error?.error?.detail === "string" ? error.error.detail.trim() : "";
        this.projectError.set(error.status === 409
          ? "A folder picker is already open. Finish that selection or enter the path manually."
          : detail || "Could not open the folder picker. Enter the project folder path manually.");
        input.focus();
      },
    });
  }
  addProject(event: Event): void {
    event.preventDefault();
    const form = event.currentTarget as HTMLFormElement;
    const path = (form.querySelector('input[type="text"]') as HTMLInputElement).value.trim();
    const team = (form.querySelector("select") as HTMLSelectElement).value;
    if (!path || this.projectBusy()) return;
    this.projectBusy.set(true); this.projectError.set("");
    this.api.addWorkspace(path, team).subscribe({
      next: payload => {
        this.workspacePayload.set(payload);
        this.projectBusy.set(false);
        form.reset();
        const added = payload.projects?.[payload.projects.length - 1];
        const guide = added?.guide;
        this.projectMessage.set(
          guide && !guide.error && guide.matched_count
            ? `Project added. Mapped ${guide.matched_count} ${guide.matched_count === 1 ? "character" : "characters"} from ${guide.filename}.`
            : "Project added.",
        );
      },
      error: () => { this.projectBusy.set(false); this.projectError.set("Could not add this project. Confirm the folder exists and is accessible."); },
    });
  }
  toggleTeam(project: Project, id: string): void {
    if (!id || this.projectBusy()) return;
    const current = project.teams ?? [];
    const teams = current.includes(id) ? current.filter(key => key !== id) : [...current, id];
    this.projectBusy.set(true);
    this.projectError.set("");
    this.api.saveLibrary({ action: "assign", project: project.id, teams }).subscribe({
      next: payload => {
        this.workspacePayload.set(payload);
        this.projectBusy.set(false);
        this.projectMessage.set(this.projectName(project.label) + " teams updated.");
      },
      error: () => { this.projectBusy.set(false); this.projectError.set("Could not update this project's teams."); },
    });
  }
  removeProject(project: Project): void {
    if (this.projectBusy()) return;
    const name = this.projectName(project.label);
    if (!window.confirm("Stop monitoring " + name + "? Its files will remain untouched.")) return;
    this.projectBusy.set(true); this.projectError.set("");
    this.api.removeWorkspace(project.id).subscribe({
      next: payload => {
        this.workspacePayload.set(payload);
        this.projectBusy.set(false);
        this.expandedProjects.update(current => {
          if (!(project.id in current)) return current;
          const next = { ...current };
          delete next[project.id];
          return next;
        });
        if (this.workspaceFilter() === project.label) this.workspaceFilter.set("all");
        this.projectMessage.set(name + " removed from monitoring.");
      },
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
    const agents = Object.values(this.store.live()).filter(agent => agent.workspace === workspace);
    const current = agents.find(agent => agent.agent_id === p.id);
    return (people ?? this.store.personas()).filter(person => {
      if (person.id === p.id) return false;
      const holder = agents.find(agent => agent.agent_id === person.id);
      if (!holder) return true;
      if (current?.is_subagent) return !!holder.is_subagent;
      if (holder.status === "stale") return true;
      return !!holder.is_subagent;
    });
  }
  assignmentLabel(persona: Persona, workspace?: string): string {
    const holder = Object.values(this.store.live()).find(agent => agent.workspace === workspace && agent.agent_id === persona.id);
    if (!holder) return persona.name + " · available";
    const name = this.conversationName(holder);
    const type = holder.is_subagent ? "worker" : "thread";
    return holder.status === "stale"
      ? persona.name + " · inactive " + type
      : persona.name + " · " + type + " " + name;
  }
  open(p: Persona, l: Live | undefined, e: Event, workspace?: string): void {
    this.priorFocus = e.currentTarget as HTMLElement;
    this.pickerSearch.set("");
    this.pickerTheme.set("");
    this.bindingError.set("");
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
    if (this.libraryOpen()) this.closeLibrary();
    else if (this.drawer()) this.close();
  }
  @HostListener("document:keydown", ["$event"]) trapFocus(
    event: KeyboardEvent,
  ): void {
    if (event.key !== "Tab" || !(this.drawer() || this.libraryOpen())) return;
    const dialog = document.querySelector<HTMLElement>(this.libraryOpen() ? "cc-character-library" : ".drawer"),
      items = dialog?.querySelectorAll<HTMLElement>(
        'button:not([disabled]),select:not([disabled]),input:not([disabled]),textarea:not([disabled]),a[href],[tabindex]:not([tabindex="-1"])',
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
  readonly pickerThemes = computed(() =>
    Array.from(new Set(this.library().characters.map(p => p.theme || "Custom"))).sort());
  readonly pickerChoices = computed(() => {
    const view = this.drawerView();
    if (!view?.live) return [];
    const search = this.pickerSearch().trim().toLowerCase();
    return this.alternatives(view.persona, view.live.workspace).filter(person =>
      (!this.pickerTheme() || (person.theme || "Custom") === this.pickerTheme()) &&
      person.name.toLowerCase().includes(search));
  });
  rebind(item: { persona: Persona; live?: Live }, id: string): void {
    this.errorAnnouncement.set("");
    this.bindingError.set("");
    if (!item.live) return;
    this.api.rebind(item.live, id).subscribe({
      next: (live) => {
        this.store.merge({...live, review_assignment: !!live.review_assignment, ambiguous: !!live.ambiguous});
        const workspace = item.live?.workspace;
        const p = this.projects().find(project => project.label === workspace)?.personas.find(person => person.id === live.agent_id)
          ?? this.unassigned(live);
        this.drawer.set({ persona: p, live, workspace });
        this.announcement.set(id ? "Character reassigned to " + p.name : "Automatic matching restored.");
      },
      error: () => {
        this.bindingError.set("That character could not be assigned. Choose another character and try again.");
        this.errorAnnouncement.set(
          "Character reassignment failed. The character may already be assigned.",
        );
      },
    });
  }
}
