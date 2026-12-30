import { ChangeDetectionStrategy, Component, input, output } from "@angular/core";
import { LibraryPayload, Project, ProjectGuide } from "./models";

export interface ProjectSummaryView extends Project {
  detected: number;
  matched: number;
}

@Component({
  selector: "cc-project-settings",
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <section class="project-manager" aria-labelledby="projects-title">
      <div class="project-heading">
        <div><div class="eyebrow">MONITORED PROJECTS</div><h2 id="projects-title">Project settings</h2></div>
        <span>{{ projects().length }} {{ projects().length === 1 ? "project" : "projects" }} · {{ totalActivity() }} active</span>
        <button class="project-collapse" type="button" aria-controls="project-settings"
          [attr.aria-expanded]="!collapsed()"
          [attr.aria-label]="collapsed() ? 'Show project settings' : 'Hide project settings'"
          (click)="collapsedChange.emit(!collapsed())">
          <span aria-hidden="true">{{ collapsed() ? "[+]" : "[−]" }}</span>
        </button>
      </div>
      <div id="project-settings" [hidden]="collapsed()">
        <form class="project-add" (submit)="addProject.emit($event)">
          <div class="project-directory">
            <label for="project-path">Project folder path</label>
            <div class="project-path-row">
              <input #projectPath id="project-path" type="text" required placeholder="C:\\Projects\\MyProject"
                [readOnly]="busy()" aria-describedby="project-help" />
              <button type="button" class="project-browse" [disabled]="busy()"
                (click)="browseProject.emit(projectPath)">Browse</button>
            </div>
          </div>
          <label>Assign team (optional)
            <select aria-label="Team for new project">
              <option value="">No team</option>
              @for (team of library().teams; track team.id) { <option [value]="team.id">{{ team.name }}</option> }
            </select>
          </label>
          <button type="submit" [disabled]="busy()">Add project</button>
        </form>
        <p id="project-help" class="project-help">Only folders you add here are monitored. If a folder contains <code>AGENTS.md</code> or <code>agents.md</code>, CommuniCore maps its documented character roles, personalities, and matching teams automatically. Removing a project stops monitoring it and keeps its files intact.</p>
        <div class="project-list">
          @for (project of projects(); track project.id) {
            <div class="project-row">
              <button class="project-focus" [title]="project.label" (click)="selectProject.emit(project)">
                <b>{{ projectNameFn()(project.label) }}</b><span>{{ project.detected }} detected &middot; {{ project.matched }} matched &middot; {{ project.active }} active · {{ project.available ? "watching" : "unavailable" }}</span>
                @if (project.guide; as guide) {
                  <small class="project-guide-badge" [class.project-guide-error]="!!guide.error" [attr.title]="guideTooltipFn()(guide)">{{ guideLabelFn()(guide) }}</small>
                }
              </button>
              <div class="team-chips">
                @for (team of library().teams; track team.id) {
                  @if (project.teams?.includes(team.id)) {
                    <button type="button" [disabled]="busy()" (click)="toggleTeam.emit({ project, teamId: team.id })"
                      [attr.aria-label]="'Remove ' + team.name + ' from ' + projectNameFn()(project.label)">{{ team.name }} &#215;</button>
                  }
                }
              </div>
              <select [attr.aria-label]="'Add team to ' + projectNameFn()(project.label)" [disabled]="busy()"
                (change)="toggleTeam.emit({ project, teamId: $any($event.target).value }); $any($event.target).value = ''">
                <option value="">+ Add team</option>
                @for (team of library().teams; track team.id) {
                  @if (!project.teams?.includes(team.id)) { <option [value]="team.id">{{ team.name }}</option> }
                }
              </select>
              <button class="remove-project" (click)="removeProject.emit(project)" [disabled]="busy()" [attr.aria-label]="'Remove ' + projectNameFn()(project.label)">Remove</button>
            </div>
            @if (project.guide?.unmatched_names?.length) {
              <div class="guide-unmatched-row" [attr.aria-label]="'Unmatched entries in ' + project.guide!.filename">
                <span class="guide-unmatched-label">Unmatched in {{ project.guide!.filename }}:</span>
                @for (entryName of project.guide!.unmatched_names!; track entryName) {
                  <button type="button" class="guide-unmatched-chip"
                    [attr.aria-label]="'Create character for ' + entryName"
                    (click)="resolveGuideEntry.emit({ project, name: entryName })">
                    + {{ entryName }}
                  </button>
                }
              </div>
            }
          } @empty { <p class="project-help">No project folders are configured yet.</p> }
        </div>
        <p class="sr-only" aria-live="polite">{{ message() }}</p>
        @if (error()) { <p role="alert" class="project-error">{{ error() }}</p> }
      </div>
    </section>
  `,
})
export class ProjectSettingsComponent {
  readonly projects = input.required<ProjectSummaryView[]>();
  readonly library = input.required<LibraryPayload>();
  readonly totalActivity = input(0);
  readonly collapsed = input(false);
  readonly busy = input(false);
  readonly message = input("");
  readonly error = input("");
  readonly projectNameFn = input.required<(label: string) => string>();
  readonly guideLabelFn = input.required<(guide: ProjectGuide) => string>();
  readonly guideTooltipFn = input.required<(guide: ProjectGuide) => string>();

  readonly collapsedChange = output<boolean>();
  readonly addProject = output<Event>();
  readonly browseProject = output<HTMLInputElement>();
  readonly selectProject = output<Project>();
  readonly toggleTeam = output<{ project: Project; teamId: string }>();
  readonly removeProject = output<Project>();
  readonly resolveGuideEntry = output<{ project: Project; name: string }>();
}
