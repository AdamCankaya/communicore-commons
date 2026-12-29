import { ChangeDetectionStrategy, Component, Injectable, computed, inject, input, signal } from "@angular/core";
import { Live, Project, statusLabel } from "./models";
import { projectDisplayName } from "./project-label";

export type AgentVisibilityMode = "ide" | "selected" | "all";

interface ProjectVisibility {
  mode: AgentVisibilityMode;
  runtimeIds: string[];
}

type VisibilitySettings = Record<string, ProjectVisibility>;

const STORAGE_KEY = "communicore.agent-visibility.v1";

@Component({
  selector: "cc-agent-visibility",
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <section class="visibility">
      <button class="visibility-toggle" type="button" [attr.aria-controls]="expanded() ? 'agent-visibility-settings' : null"
        [attr.aria-expanded]="expanded()" (click)="expanded.set(!expanded())">
        Manage Agents <span aria-hidden="true">{{ expanded() ? "−" : "+" }}</span>
      </button>
      @if (!expanded() && usingLogFallback()) {
        <span class="visibility-help">Showing detected conversations. Open tab data unavailable.</span>
      }
      @if (expanded()) {
        <div id="agent-visibility-settings" class="visibility-panel">
          <h3>Choose which agents appear</h3>
          <p class="visibility-help">IDE conversations follows an IDE’s open-conversation list when available. Local Codex session logs do not report open tabs, so this mode falls back to all detected top-level conversations for those logs. Workers stay hidden.</p>
          @for (project of shownProjects(); track project.id) {
            <fieldset class="visibility-project">
              <legend [attr.title]="project.label">{{ displayProjectName(project) }}</legend>
              <label>
                <input type="radio" [name]="'visibility-' + project.id" value="ide"
                  [checked]="mode(project) === 'ide'" (change)="setMode(project, 'ide')" />
                IDE conversations
              </label>
              <label>
                <input type="radio" [name]="'visibility-' + project.id" value="selected"
                  [checked]="mode(project) === 'selected'" (change)="setMode(project, 'selected')" />
                Selected agents
              </label>
              <label>
                <input type="radio" [name]="'visibility-' + project.id" value="all"
                  [checked]="mode(project) === 'all'" (change)="setMode(project, 'all')" />
                All activity
              </label>
              @if (mode(project) === "selected") {
                <ul class="visibility-agents" [attr.aria-label]="'Agents in ' + displayProjectName(project)"
                  [attr.title]="project.label">
                  @for (agent of agentsFor(project); track agent.runtime_id) {
                    <li>
                      <label>
                        <input type="checkbox" [checked]="selected(project, agent)"
                          (change)="setSelected(project, agent, $any($event.target).checked)" />
                        <span>{{ agentLabel(agent, project) }}</span>
                        @if (agent.is_subagent) { <small>Worker</small> }
                        <small>{{ statusLabel(agent.status) }}</small>
                      </label>
                    </li>
                  } @empty {
                    <li class="visibility-help">No detected agents in this project yet.</li>
                  }
                </ul>
              }
            </fieldset>
          } @empty {
            <p class="visibility-help">Add a project to manage its visible agents.</p>
          }
        </div>
      }
    </section>
  `,
  styles: [`
    :host { display: block; min-width: 0; }
    .visibility { color: #fff1ce; font-family: "Space Grotesk", Arial, sans-serif; }
    .visibility-toggle { display: inline-flex; align-items: center; gap: 9px; padding: 8px 12px; border: 1px solid #9b8b69; border-radius: 4px 10px; background: #182d53; color: #fff0cf; font: 11px "IBM Plex Mono", ui-monospace, monospace; cursor: pointer; }
    .visibility-toggle:hover, .visibility-toggle:focus-visible { border-color: #ffe3a1; background: #24416d; }
    .visibility-panel { max-width: 100%; margin-bottom: 12px; margin-top: 10px; padding: 12px 14px; border: 1px solid #394675; border-radius: 4px 12px; background: #101d4b; }
    h3 { margin: 0 0 5px; font-size: 14px; }
    .visibility-help { margin: 0 0 9px; color: #ded3b5; font-size: 12px; line-height: 1.45; }
    .visibility-project { min-width: 0; overflow-wrap: anywhere; display: flex; flex-wrap: wrap; align-items: center; gap: 8px 14px; margin: 9px 0 0; padding: 8px 10px; border: 1px solid #394675; border-radius: 4px 9px; }
    legend { padding: 0 5px; color: #75e3cb; font: 11px "IBM Plex Mono", ui-monospace, monospace; }
    .visibility-project > label, .visibility-agents label { display: inline-flex; align-items: center; gap: 6px; font-size: 12px; cursor: pointer; }
    input { accent-color: #75e3cb; }
    .visibility-agents { flex: 1 0 100%; display: grid; grid-template-columns: repeat(auto-fit, minmax(min(190px, 100%), 1fr)); gap: 4px 12px; margin: 3px 0 0; padding: 8px 0 0; border-top: 1px solid #394675; list-style: none; }
    .visibility-agents label { width: 100%; min-width: 0; overflow-wrap: anywhere; }
    legend { max-width: 100%; overflow-wrap: anywhere; }
    small { margin-left: auto; color: #aebbd1; font: 10px "IBM Plex Mono", ui-monospace, monospace; }
    @media (max-width: 680px) { .visibility-panel { padding: 10px; } .visibility-project { align-items: start; flex-direction: column; } }
  `],
})
export class AgentVisibilityComponent {
  readonly statusLabel = statusLabel;
  readonly projects = input.required<Project[]>();
  readonly agents = input.required<Live[]>();
  readonly projectFilter = input.required<string>();
  readonly expanded = signal(false);
  readonly shownProjects = computed(() => {
    const filter = this.projectFilter();
    return this.projects().filter(project => filter === "all" || project.label === filter);
  });
  private readonly visibility = inject(AgentVisibilityService);
  displayProjectName(project: Project): string {
    return projectDisplayName(project.label, this.projects());
  }
  readonly usingLogFallback = computed(() => this.shownProjects().some(project =>
    this.mode(project) === "ide" && this.agentsFor(project).some(agent =>
      !agent.is_subagent && agent.ide_open == null)));

  mode(project: Project): AgentVisibilityMode { return this.visibility.mode(project.id); }
  setMode(project: Project, mode: AgentVisibilityMode): void { this.visibility.setMode(project.id, mode); }
  agentsFor(project: Project): Live[] {
    return this.agents().filter(agent => agent.workspace === project.label);
  }
  selected(project: Project, agent: Live): boolean {
    return this.visibility.selected(project.id, agent.runtime_id);
  }
  setSelected(project: Project, agent: Live, checked: boolean): void {
    this.visibility.setSelected(project.id, agent.runtime_id, checked);
  }
  agentLabel(agent: Live, project: Project): string {
    const title = agent.thread_title?.trim();
    const base = title || agent.agent_nickname?.trim() || agent.agent_role?.trim() ||
      "Conversation " + agent.runtime_id.slice(-8);
    const duplicates = this.agentsFor(project).filter(other =>
      (other.thread_title?.trim() || other.agent_nickname?.trim() || other.agent_role?.trim()) === base,
    );
    return duplicates.length > 1 ? base + " · " + agent.runtime_id.slice(-8) : base;
  }
}

@Injectable({ providedIn: "root" })
export class AgentVisibilityService {
  private readonly settings = signal<VisibilitySettings>({});

  constructor() {
    try {
      if (typeof localStorage === "undefined") return;
      const raw: unknown = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? "{}");
      if (!raw || typeof raw !== "object" || Array.isArray(raw)) return;
      const restored: VisibilitySettings = {};
      for (const [id, value] of Object.entries(raw)) {
        if (!value || typeof value !== "object") continue;
        const candidate = value as Partial<ProjectVisibility>;
        if (!["ide", "selected", "all"].includes(candidate.mode ?? "")) continue;
        restored[id] = {
          mode: candidate.mode as AgentVisibilityMode,
          runtimeIds: Array.isArray(candidate.runtimeIds)
            ? candidate.runtimeIds.filter((item): item is string => typeof item === "string" && item.length <= 160)
            : [],
        };
      }
      this.settings.set(restored);
    } catch {
      // Storage may be blocked or contain invalid JSON. Default to IDE conversations.
    }
  }

  mode(projectId: string): AgentVisibilityMode {
    return this.settings()[projectId]?.mode ?? "ide";
  }

  selected(projectId: string, runtimeId: string): boolean {
    return this.settings()[projectId]?.runtimeIds.includes(runtimeId) ?? false;
  }

  visible(agent: Live, project: Project): boolean {
    if (agent.workspace !== project.label) return false;
    switch (this.mode(project.id)) {
      case "all":
        return true;
      case "selected":
        return this.selected(project.id, agent.runtime_id);
      case "ide":
        // The IDE-open signal is authoritative when available. Without it, show
        // detected top-level conversations and explain that fallback in the UI.
        return agent.ide_open == null
          ? !agent.is_subagent
          : agent.ide_open === true && !agent.is_subagent;
    }
  }

  setMode(projectId: string, mode: AgentVisibilityMode): void {
    if (!["ide", "selected", "all"].includes(mode)) return;
    this.update(projectId, { ...this.settings()[projectId], mode, runtimeIds: this.settings()[projectId]?.runtimeIds ?? [] });
  }

  setSelected(projectId: string, runtimeId: string, checked: boolean): void {
    const current = new Set(this.settings()[projectId]?.runtimeIds ?? []);
    if (checked) current.add(runtimeId);
    else current.delete(runtimeId);
    this.update(projectId, { mode: "selected", runtimeIds: [...current] });
  }

  private update(projectId: string, value: ProjectVisibility): void {
    const next = { ...this.settings(), [projectId]: value };
    this.settings.set(next);
    try {
      if (typeof localStorage !== "undefined") localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
    } catch {
      // The in-memory choice still applies for this session.
    }
  }
}
