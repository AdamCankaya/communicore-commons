import { ChangeDetectionStrategy, Component, input, output } from "@angular/core";
import { DatePipe } from "@angular/common";
import { Live, Persona, statusLabel } from "./models";

export interface DrawerViewItem {
  persona: Persona;
  live?: Live;
  workspace?: string;
  tools: string;
}

@Component({
  selector: "cc-pavilion-notes-drawer",
  standalone: true,
  imports: [DatePipe],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="scrim" (click)="close.emit()" aria-hidden="true"></div>
    <aside
      class="drawer"
      role="dialog"
      aria-modal="true"
      [attr.aria-labelledby]="'drawer-title'"
    >
      <div class="drawer-head">
        <div class="eyebrow">
          PAVILION NOTES <span>· {{ item().persona.id }}</span>
        </div>
        <button
          class="close-button"
          (click)="close.emit()"
          aria-label="Close Pavilion Notes"
        >
          ×
        </button>
      </div>
      <div class="drawer-person">
        <img
          [src]="avatarFn()(item().persona)"
          [alt]="item().persona.name + ' avatar'"
        />
        <div>
          <span class="eyebrow">{{ isDemo() ? "CHARACTER PROFILE" : "LIVE AGENT" }}</span>
          <h2 id="drawer-title">{{ item().persona.name }}</h2>
          @if (isDemo() && item().persona.role_tags.length) {
            <span class="role">Specialties · {{ item().persona.role_tags.join(" · ") }}</span>
          }
        </div>
      </div>
      @if (isDemo()) {
        <div class="drawer-section">
          <div class="eyebrow">PERSONALITY</div>
          <p>{{ item().persona.personality || "No personality added." }}</p>
        </div>
        <div class="drawer-section">
          <div class="eyebrow">BACKSTORY</div>
          <p>{{ item().persona.background || "No backstory added." }}</p>
        </div>
      } @else {
        @if (item().persona.guide_source || item().persona.guide_role) {
          <div class="drawer-section">
            <div class="eyebrow">PROJECT GUIDE <span>· {{ item().persona.guide_source || "AGENTS.md" }}</span></div>
            @if (item().persona.guide_role) { <p>Role · {{ item().persona.guide_role }}</p> }
            @if (item().persona.role_tags.length) { <p>Specialties · {{ item().persona.role_tags.join(" · ") }}</p> }
            @if (item().persona.personality) { <p>Personality · {{ item().persona.personality }}</p> }
            @if (item().persona.background) { <p>Background · {{ item().persona.background }}</p> }
          </div>
        }
        <div class="drawer-section">
          <div class="eyebrow">AGENT CAPABILITIES</div>
          <p>Codex role · {{ codexRoleFn()(item()) }}</p>
          <p>File access · {{ fileAccessFn()(item().live) }}</p>
          @if (item().live?.model) { <p>Model · {{ item().live?.model }}</p> }
          <p>Recently used tools · {{ item().tools || "None observed" }}</p>
        </div>
        <div class="drawer-section">
          <div class="eyebrow">INFERRED FROM FIRST PROMPT</div>
          @if (item().live?.prompt_profile; as profile) {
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
        <p>{{ displayStatusFn()(item().live) === "idle" ? "Waiting for activity" : item().live?.current_task || "Waiting for the next turn." }}</p>
      </div>
      <div class="drawer-section runtime">
        <div class="eyebrow">CURRENT PRESENCE</div>
        <div class="runtime-grid">
          @if (item().live?.thread_title) { <span>CONVERSATION</span><b>{{ item().live?.thread_title }}</b> }
          <span>STATUS</span><b>{{ statusLabel(displayStatusFn()(item().live)) }}</b
          ><span>PROJECT</span
          ><b [attr.title]="item().workspace">{{ item().workspace ? projectNameFn()(item().workspace!) : "Available" }}</b
          ><span>THREAD</span
          ><b class="mono">{{
            item().live?.runtime_id ?? "No active thread"
          }}</b
          ><span>TURN COUNT</span><b>{{ item().live?.turn_count ?? 0 }}</b>
          @if (item().live?.agent_nickname) { <span>CODEX NAME</span><b>{{ item().live?.agent_nickname }}</b> }
          @if (isDemo() && item().live?.read_only === true) { <span>PERMISSIONS</span><b>READ ONLY</b> }
          @if (isDemo() && item().live?.agent_role) { <span>CODEX ROLE</span><b>{{ item().live?.agent_role }}</b> }
        </div>
      </div>
      <div class="drawer-section">
        <div class="eyebrow">ASSIGN A CHARACTER</div>
        @if (item().live; as agent) {
          <p class="assignment-note">Saved for this agent in <span [attr.title]="agent.workspace">{{ projectNameFn()(agent.workspace) }}</span>.</p>
          @if (agent.review_assignment) {
            <p class="assignment-note">The old settings saved a slot without its theme. Confirm this character or choose another.</p>
            <button type="button" class="quiet-button" (click)="rebind.emit({ item: item(), agentId: agent.agent_id })">Keep {{ item().persona.name }}</button>
          }
          @if (agent.ambiguous) {
            <p class="binding-error">Multiple matches or the character is already in use. Choose a character below.</p>
          }
          <div class="assign-row">
            <input type="search" aria-label="Search available characters" placeholder="Find a character"
              [value]="pickerSearch()" (input)="pickerSearchChange.emit($any($event.target).value)" />
            <select aria-label="Character theme" [value]="pickerTheme()" (change)="pickerThemeChange.emit($any($event.target).value)">
              <option value="">All themes</option>
              @for (theme of pickerThemes(); track theme) { <option [value]="theme">{{ theme }}</option> }
            </select>
          </div>
          <div class="portrait-picker">
            @for (person of pickerChoices(); track person.id) {
              <button type="button" [title]="assignmentLabelFn()(person, agent.workspace)"
                [attr.aria-label]="'Assign ' + person.name + ' from ' + (person.theme || 'Custom')"
                (click)="rebind.emit({ item: item(), agentId: person.id })">
                <img [src]="avatarFn()(person)" alt="" /><span>{{ person.name }}</span>
                <small>{{ person.theme }}</small>
              </button>
            } @empty { <p>No available characters match.</p> }
          </div>
          @if (!isDemo()) {
            <button type="button" class="quiet-button automatic-binding" (click)="rebind.emit({ item: item(), agentId: '' })">Reset to automatic</button>
          }
        } @else {
          <p class="assignment-note">Choose an agent with activity to assign a character.</p>
        }
        @if (bindingError()) { <p class="binding-error" role="alert">{{ bindingError() }}</p> }
      </div>
      <div class="drawer-section recent">
        <div class="recent-heading">
          <div class="eyebrow">RECENT ACTIVITY</div>
          <span>{{ item().live?.history?.length ?? 0 }} EVENTS</span>
        </div>
        @for (e of item().live?.history ?? []; track $index) {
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
  `,
})
export class PavilionNotesDrawerComponent {
  readonly statusLabel = statusLabel;
  readonly item = input.required<DrawerViewItem>();
  readonly isDemo = input(false);
  readonly bindingError = input("");
  readonly pickerSearch = input("");
  readonly pickerTheme = input("");
  readonly pickerThemes = input<string[]>([]);
  readonly pickerChoices = input<Persona[]>([]);
  readonly avatarFn = input.required<(p: Persona) => string>();
  readonly codexRoleFn = input.required<(item: { persona: Persona; live?: Live }) => string>();
  readonly fileAccessFn = input.required<(live?: Live) => string>();
  readonly displayStatusFn = input.required<(live?: Live) => string>();
  readonly projectNameFn = input.required<(label: string) => string>();
  readonly assignmentLabelFn = input.required<(p: Persona, workspace?: string) => string>();
  readonly close = output<void>();
  readonly pickerSearchChange = output<string>();
  readonly pickerThemeChange = output<string>();
  readonly rebind = output<{ item: { persona: Persona; live?: Live }; agentId: string }>();
}
