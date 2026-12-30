import {
  ChangeDetectionStrategy,
  Component,
  computed,
  effect,
  input,
  output,
  signal,
  OnDestroy,
} from "@angular/core";
import { projectDisplayName } from "./project-label";
import { LibraryPayload, Live, Persona, Project, Team } from "./models";
import { AnimatedAvatarComponent } from "./animated-avatar";
import {
  animationPresets,
  AnimationPresetId,
  AnimationStatus,
  effectsFor,
  inheritedEffect,
  animationEffects,
  normalizePreset,
  normalizeOverrides,
} from "./avatar-animation";
import { AnimationPreviewController } from "./animation-preview";
import { AnimationOverrides } from "./models";

interface CharacterDraft {
  id?: string;
  name: string;
  theme: string;
  personality: string;
  background: string;
  roles: string;
  portrait: string;
  preset: AnimationPresetId;
  overrides: AnimationOverrides;
}

@Component({
  selector: "cc-character-library",
  standalone: true,
  imports: [AnimatedAvatarComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="library-backdrop" (click)="cancelCharacterEdit(); close.emit()">
      <section
        class="library"
        role="dialog"
        aria-modal="true"
        aria-labelledby="library-title"
        (click)="$event.stopPropagation()"
      >
        <header class="library-head">
          <div>
            <span class="eyebrow">COMMUNICORE / CAST MANAGEMENT</span>
            <h2 id="library-title">Character Library</h2>
            <p>Browse characters and organize recurring agents into teams.</p>
          </div>
          <button
            type="button"
            class="icon-button"
            aria-label="Close character library"
            (click)="cancelCharacterEdit(); close.emit()"
          >
            ×
          </button>
        </header>
        @if (error()) {
          <p class="library-error" role="alert">{{ error() }}</p>
        }
        <nav class="library-tabs" aria-label="Library sections">
          <button
            type="button"
            [class.selected]="tab() === 'characters'"
            (click)="setTab('characters')"
          >
            Characters <span>{{ library().characters.length }}</span></button
          ><button
            type="button"
            [class.selected]="tab() === 'teams'"
            (click)="setTab('teams')"
          >
            Teams <span>{{ library().teams.length }}</span>
          </button>
          <span class="library-pack-controls">
            <button type="button" class="quiet-button" (click)="exportPack.emit()">Export pack</button>
            <label class="quiet-button pack-import-label">Import pack
              <input type="file" accept="application/json,.json" hidden (change)="onImportFile($event)" />
            </label>
          </span>
        </nav>
        @if (importConflictPrompt(); as pending) {
          <div class="library-import-bar" role="region" aria-label="Import library pack">
            <span>Ready to import pack. On conflict:</span>
            <select aria-label="Import conflict policy" [value]="importConflict()"
              (change)="importConflict.set($any($event.target).value)">
              <option value="skip">Skip existing</option>
              <option value="duplicate">Duplicate copies</option>
              <option value="overwrite">Overwrite custom</option>
            </select>
            <button type="button" class="quiet-button" (click)="confirmImport()">Import</button>
            <button type="button" class="quiet-button" (click)="importConflictPrompt.set(null)">Cancel</button>
          </div>
        }
        @if (packMessage()) {
          <p class="library-pack-msg" role="status">{{ packMessage() }}</p>
        }
        @if (tab() === "characters") {
          <div class="library-layout">
            <section class="library-browser" aria-label="Browse characters">
              <div class="library-tools">
                <label class="sr-label" for="character-search"
                  >Search characters</label
                ><input
                  id="character-search"
                  type="search"
                  placeholder="Search characters…"
                  [value]="search()"
                  (input)="search.set($any($event.target).value)"
                /><label class="sr-label" for="character-theme"
                  >Filter by theme</label
                ><select
                  id="character-theme"
                  [value]="theme()"
                  (change)="theme.set($any($event.target).value)"
                >
                  <option value="all">All themes</option>
                  @for (value of themes(); track value) {
                    <option [value]="value">{{ value }}</option>
                  }</select
                ><button
                  type="button"
                  class="gold-button"
                  (click)="newCharacter()"
                >
                  + New character
                </button>
              </div>
              <div class="character-grid">
                @for (person of visibleCharacters(); track person.id) {
                  <button
                    type="button"
                    class="character-card"
                    [class.active]="selectedId() === person.id"
                    (click)="selectedId.set(person.id)"
                  >
                    <img
                      [src]="
                        person.avatar_sprite ||
                        person.avatar_url ||
                        person.avatar
                      "
                      [alt]="person.name + ' portrait'"
                      loading="lazy"
                    /><strong>{{ person.name }}</strong
                    ><small>{{ person.theme || "Custom" }}</small>
                    @if (assignmentCount(person.id)) {
                      <span class="usage"
                        >{{ assignmentCount(person.id) }} active</span
                      >
                    }
                  </button>
                } @empty {
                  <p class="library-empty">No characters match this search.</p>
                }
              </div>
            </section>
            <aside class="profile" aria-label="Character profile">
              @if (selected(); as person) {
                <img
                  class="profile-image"
                  [src]="
                    person.avatar_sprite || person.avatar_url || person.avatar
                  "
                  [alt]="person.name + ' portrait'"
                /><span class="eyebrow">{{
                  person.theme || "Custom character"
                }}</span>
                <h3>{{ person.name }}</h3>
                @if (person.role_tags.length) {
                  <p class="tags">{{ person.role_tags.join(" · ") }}</p>
                }
                <div class="profile-copy">
                  <strong>Personality</strong>
                  <p>{{ person.personality || "No personality note yet." }}</p>
                  <strong>Backstory</strong>
                  <p>{{ person.background || "No backstory yet." }}</p>
                </div>
                <p class="profile-usage">
                  {{ assignmentCount(person.id) }} current agent assignments
                </p>
                @if (person.custom) {
                  <button
                    type="button"
                    class="quiet-button"
                    (click)="editCharacter(person)"
                  >
                    Edit character
                  </button>
                }
              } @else {
                <p class="library-empty">
                  Choose a character to see its profile.
                </p>
              }
            </aside>
          </div>
          @if (editingCharacter()) {
            <form class="edit-form" (submit)="saveCharacter($event)">
              <div class="form-title">
                <h3>
                  {{
                    editingCharacter()?.id ? "Edit character" : "New character"
                  }}
                </h3>
                <button
                  type="button"
                  class="text-button"
                  (click)="cancelCharacterEdit()"
                >
                  Cancel
                </button>
              </div>
              <label
                >Name<input
                  required
                  maxlength="80"
                  [value]="editingCharacter()?.name || ''"
                  (input)="
                    patchCharacter('name', $any($event.target).value)
                  " /></label
              ><label
                >Theme<input
                  maxlength="50"
                  [value]="editingCharacter()?.theme || ''"
                  (input)="
                    patchCharacter('theme', $any($event.target).value)
                  " /></label
              ><label
                >Personality<textarea
                  rows="2"
                  [value]="editingCharacter()?.personality || ''"
                  (input)="
                    patchCharacter('personality', $any($event.target).value)
                  "
                ></textarea></label
              ><label
                >Backstory<textarea
                  rows="2"
                  [value]="editingCharacter()?.background || ''"
                  (input)="
                    patchCharacter('background', $any($event.target).value)
                  "
                ></textarea></label
              ><label
                >Specialties, separated by commas<input
                  [value]="editingCharacter()?.roles || ''"
                  (input)="
                    patchCharacter('roles', $any($event.target).value)
                  " /></label
              ><label
                >Portrait image<input
                  type="file"
                  accept="image/png,image/jpeg"
                  (change)="readPortrait($event)"
              /></label>
              <section class="animation-editor" aria-label="Animations">
                <div class="animation-heading">
                  <h4>Animations</h4>
                  <button
                    type="button"
                    class="text-button"
                    (click)="patchCharacter('preset', 'classic')"
                  >
                    Reset to Classic
                  </button>
                </div>
                <label
                  >Movement style<select
                    aria-label="Animation preset"
                    [value]="editingCharacter()?.preset || 'classic'"
                    (change)="
                      patchCharacter('preset', $any($event.target).value)
                    "
                  >
                    @for (preset of presets; track preset.id) {
                      <option [value]="preset.id">{{ preset.name }}</option>
                    }
                  </select></label
                >
                <p class="animation-description">{{ presetDescription() }}</p>
                @if (!editingCharacter()?.id && !editingCharacter()?.portrait) {
                  <p class="animation-description">
                    Choose an image to replace this sample portrait.
                  </p>
                }
                <div class="animation-preview">
                  <app-animated-avatar
                    [src]="previewPortrait()"
                    [identity]="'library-preview'"
                    [characterId]="'library-preview'"
                    [status]="previewStatus()"
                    [preset]="editingCharacter()?.preset || 'classic'"
                    [replay]="previewReplay()"
                    [overrides]="editingCharacter()?.overrides || {}"
                    [paused]="previewPaused()"
                  />
                  <div class="preview-caption" role="status">
                    <strong>{{ previewStatus() === "tool" ? "Using Tool" : previewStatus() }} &middot; {{ previewEffect().name }}</strong>
                    <span>{{ previewEffect().description }}</span>
                  </div>
                </div>
                <div
                  class="preview-controls"
                  role="group"
                  aria-label="Preview states"
                >
                  @for (state of previewStates; track state) {
                    <button
                      type="button"
                      [attr.aria-pressed]="previewStatus() === state"
                      [class.active]="previewStatus() === state"
                      (click)="selectPreviewState(state)"
                    >
                      {{ state === "tool" ? "Using Tool" : state }}
                    </button>
                  }
                  <button
                    type="button"
                    [disabled]="
                      previewStatus() !== 'done' && previewStatus() !== 'error'
                    "
                    (click)="replayPreview()"
                  >
                    Replay
                  </button>
                </div>
                <div
                  class="preview-sequences"
                  role="group"
                  aria-label="Preview sequences"
                >
                  <button
                    type="button"
                    (click)="playPreviewSequence('lifecycle')"
                  >
                    Play lifecycle
                  </button>
                  <button type="button" (click)="playPreviewSequence('error')">
                    Play error scenario
                  </button>
                  <button type="button" (click)="togglePreviewPause()">
                    {{ previewPaused() ? "Resume preview" : "Pause preview" }}
                  </button>
                  <span class="sr-only" aria-live="polite">{{
                    preview.running()
                      ? "Preview sequence running"
                      : "Preview sequence stopped"
                  }}</span>
                </div>
                <button
                  type="button"
                  class="customize-toggle"
                  [attr.aria-expanded]="customizeAnimations()"
                  (click)="toggleCustomizeAnimations()"
                >
                  Customize individual animations
                </button>
                <p class="animation-description">
                  Inherited effects follow the preset. Choose an effect to
                  customize one state. No animation keeps that state still.
                  @if (editingCharacter()?.preset === "static") {
                    Static pauses every effect and keeps your choices.
                  }
                  @if (animationDirty()) {
                    <span role="status">Unsaved animation changes</span>
                  }
                </p>
                @if (customizeAnimations()) {
                  <div
                    class="state-customizations"
                    aria-label="Customize individual animations"
                  >
                    <div class="animation-row animation-row-head">
                      <span>State</span><span>Animation and preview</span>
                    </div>
                    @for (state of previewStates; track state) {
                      <div class="animation-row">
                        <strong>{{
                          state === "tool" ? "Using Tool" : state
                        }}</strong>
                        <div class="animation-choice">
                          <select
                            [attr.aria-label]="state + ' animation'"
                            [value]="
                              editingCharacter()?.overrides[state] || 'inherit'
                            "
                            (change)="
                              setStateEffect(state, $any($event.target).value)
                            "
                          >
                            <option value="inherit">
                              Inherit &mdash;
                              {{
                                inheritedEffect(
                                  editingCharacter()?.preset || "classic",
                                  state
                                ).name
                              }}
                            </option>
                            @for (
                              effect of effectsFor(state);
                              track effect.id
                            ) {
                              <option [value]="effect.id">
                                {{ effect.name }}
                              </option>
                            }
                          </select>
                          <button type="button" aria-label="Play {{ state }} animation" (click)="playState(state)">
                            Play
                          </button>
                          @if (editingCharacter()?.overrides[state]) {
                            <button
                              type="button"
                              aria-label="Reset {{ state }} animation"
                              (click)="resetStateEffect(state)"
                            >
                              Reset
                            </button>
                          }
                        </div>
                      </div>
                    }
                    <button
                      type="button"
                      (click)="resetAllEffects()"
                      [disabled]="!hasOverrides()"
                    >
                      Reset all overrides
                    </button>
                  </div>
                }
              </section>
              @if (formError()) {
                <p class="library-error" role="alert">{{ formError() }}</p>
              }
              <button type="submit" class="gold-button">Save character</button>
            </form>
          }
        } @else {
          <section class="teams-area">
            <div class="teams-toolbar">
              <div>
                <h3>Teams</h3>
                <p>
                  Group recurring characters and add matching names for their
                  agents.
                </p>
              </div>
              <button type="button" class="gold-button" (click)="newTeam()">
                + New team
              </button>
            </div>
            <div class="team-list">
              @for (team of library().teams; track team.id) {
                <article
                  class="team-card"
                  [class.team-selected]="editingTeam()?.id === team.id"
                >
                  <button
                    type="button"
                    class="team-summary"
                    (click)="
                      editingTeam.set(
                        editingTeam()?.id === team.id ? null : copyTeam(team)
                      )
                    "
                  >
                    <span class="team-count">{{
                      team.members.length.toString().padStart(2, "0")
                    }}</span><span class="team-info"
                      ><strong>{{ team.name }}</strong
                      ><small
                        >{{ team.builtin ? "Built-in team" : "Custom team" }} ·
                        {{ projectsUsing(team.id).length }} projects</small
                      ></span
                    ><span aria-hidden="true">{{
                      editingTeam()?.id === team.id ? "−" : "+"
                    }}</span>
                  </button>
                  @if (editingTeam()?.id === team.id) {
                    <div class="team-detail">
                      @if (!team.builtin) {
                        <label
                          >Team name<input
                            [value]="editingTeam()?.name || ''"
                            (input)="patchTeamName($any($event.target).value)"
                        /></label>
                        <div class="team-actions">
                          <button
                            type="button"
                            class="quiet-button"
                            (click)="duplicateTeam(team)"
                          >
                            Duplicate
                          </button>
                          <button
                            type="button"
                            class="danger-button"
                            (click)="deleteTeam(team)"
                          >
                            Delete team
                          </button>
                        </div>
                      } @else {
                        <p class="profile-usage">
                          Built-in team. Duplicate it to change its members or
                          matching names.
                        </p>
                        <div class="team-picker">
                          @for (
                            person of teamCharacters(team);
                            track person.id
                          ) {
                            <div class="team-pick">
                              <img
                                [src]="
                                  person.avatar_sprite ||
                                  person.avatar_url ||
                                  person.avatar
                                "
                                [alt]="person.name"
                              /><span>{{ person.name }}</span
                              ><small>{{ aliasesFor(team, person.id) }}</small>
                            </div>
                          }
                        </div>
                        <button
                          type="button"
                          class="quiet-button"
                          (click)="duplicateTeam(team)"
                        >
                          Duplicate to customize
                        </button>
                      }
                      @if (!team.builtin) {
                        <h4>Characters and matching names</h4>
                        <div class="team-members">
                          @for (
                            person of teamCharacters(editingTeam() || team);
                            track person.id
                          ) {
                            <div class="team-member">
                              <img
                                [src]="
                                  person.avatar_sprite ||
                                  person.avatar_url ||
                                  person.avatar
                                "
                                [alt]="person.name"
                              /><span
                                ><strong>{{ person.name }}</strong
                                ><input
                                  [attr.aria-label]="
                                    'Matching aliases for ' + person.name
                                  "
                                  [value]="
                                    aliasesFor(editingTeam() || team, person.id)
                                  "
                                  placeholder="Alias, another alias"
                                  (input)="
                                    patchAliases(
                                      editingTeam() || team,
                                      person.id,
                                      $any($event.target).value
                                    )
                                  "
                              /></span>
                              @if (memberActiveCount(person.id)) {
                                <small
                                  >{{
                                    memberActiveCount(person.id)
                                  }}
                                  active</small
                                >
                              }
                              <button
                                type="button"
                                class="remove-member"
                                [attr.aria-label]="
                                  'Remove ' + person.name + ' from team'
                                "
                                (click)="
                                  removeMember(editingTeam() || team, person.id)
                                "
                              >
                                ×
                              </button>
                            </div>
                          } @empty {
                            <p class="library-empty">
                              This team has no members yet.
                            </p>
                          }
                        </div>
                        <h4>Pick another character</h4>
                        <div class="team-picker">
                          @for (
                            person of availableCharacters(
                              editingTeam() || team
                            );
                            track person.id
                          ) {
                            <button
                              type="button"
                              class="team-pick"
                              [attr.aria-label]="
                                'Add ' + person.name + ' to team'
                              "
                              (click)="
                                addMember(editingTeam() || team, person.id)
                              "
                            >
                              <img
                                [src]="
                                  person.avatar_sprite ||
                                  person.avatar_url ||
                                  person.avatar
                                "
                                [alt]="person.name"
                              /><span>{{ person.name }}</span
                              ><small>{{ person.theme || "Custom" }}</small>
                            </button>
                          }
                        </div>
                      }
                      @if (projectsUsing(team.id).length) {
                        <p class="used-by">
                          Used by {{ projectsUsing(team.id).join(", ") }}
                        </p>
                      }
                      @if (!team.builtin) {
                        <button
                          type="button"
                          class="gold-button save-team"
                          (click)="saveTeam(team)"
                        >
                          Save team changes
                        </button>
                      }
                    </div>
                  }
                </article>
              } @empty {
                <p class="library-empty">
                  No teams yet. Create one for recurring agents.
                </p>
              }
            </div>
            @if (editingTeam() && !editingTeam()?.id) {
              <form
                class="edit-form team-new-form"
                (submit)="createTeam($event)"
              >
                <h3>New team</h3>
                <label
                  >Name<input
                    required
                    [value]="editingTeam()?.name || ''"
                    (input)="patchTeamName($any($event.target).value)"
                /></label>
                <h4>Choose members</h4>
                <div class="team-picker">
                  @for (person of library().characters; track person.id) {
                    <button
                      type="button"
                      class="team-pick"
                      [attr.aria-pressed]="hasDraftMember(person.id)"
                      [class.active]="hasDraftMember(person.id)"
                      (click)="toggleDraftMember(person)"
                    >
                      <img
                        [src]="
                          person.avatar_sprite ||
                          person.avatar_url ||
                          person.avatar
                        "
                        [alt]="person.name"
                      /><span>{{ person.name }}</span
                      ><small>{{ person.theme || "Custom" }}</small>
                    </button>
                  }
                </div>
                @for (member of editingTeam()?.members || []; track member.id) {
                  <label
                    >Aliases for {{ characterName(member.id)
                    }}<input
                      [value]="member.aliases.join(', ')"
                      (input)="
                        patchAliases(
                          editingTeam()!,
                          member.id,
                          $any($event.target).value
                        )
                      "
                  /></label>
                }
                <button type="submit" class="gold-button">Create team</button>
              </form>
            }
          </section>
        }
      </section>
    </div>
  `,
  styleUrl: "./character-library.css",
})
export class CharacterLibraryComponent implements OnDestroy {
  readonly presets = animationPresets;
  readonly previewStates: readonly AnimationStatus[] = [
    "idle",
    "thinking",
    "tool",
    "done",
    "error",
  ];
  readonly previewStatus = signal<AnimationStatus>("idle");
  readonly effectsFor = effectsFor;
  readonly inheritedEffect = inheritedEffect;
  readonly customizeAnimations = signal(false);
  readonly preview = new AnimationPreviewController((state) => {
    this.previewStatus.set(state);
  });
  readonly previewPaused = this.preview.paused;
  readonly previewReplay = signal(0);
  readonly previewEffect = computed(() => {
    const state = this.previewStatus();
    const draft = this.editingCharacter();
    const effect = draft?.preset !== "static" && animationEffects.find(e => e.id === draft?.overrides[state]);
    return effect || inheritedEffect(draft?.preset ?? "classic", state);
  });
  readonly hasOverrides = computed(
    () => Object.keys(this.editingCharacter()?.overrides ?? {}).length > 0,
  );
  readonly animationDirty = computed(() => {
    const draft = this.editingCharacter();
    if (!draft) return false;
    const saved = this.library().characters.find(person => person.id === draft.id)?.animation;
    const original = normalizeOverrides(saved?.overrides);
    return normalizePreset(saved?.preset) !== draft.preset ||
      this.previewStates.some(state => draft.overrides[state] !== original[state]);
  });
  readonly presetDescription = computed(
    () =>
      this.presets.find(
        (p) => p.id === (this.editingCharacter()?.preset || "classic"),
      )?.description ?? this.presets[0].description,
  );
  readonly previewPortrait = computed(() => {
    const draft = this.editingCharacter();
    const characters = this.library().characters;
    const person = draft?.id
      ? characters.find((p) => p.id === draft.id)
      : characters[0];
    return (
      draft?.portrait ||
      person?.avatar_sprite ||
      person?.avatar_url ||
      person?.avatar ||
      ""
    );
  });
  readonly library = input.required<LibraryPayload>();
  readonly projects = input.required<Project[]>();
  readonly agents = input.required<Live[]>();
  readonly error = input("");
  readonly packMessage = input("");
  readonly initialCharacterName = input("");
  readonly save = output<Record<string, unknown>>();
  readonly exportPack = output<void>();
  readonly importPack = output<{ pack: Record<string, unknown>; conflict: "skip" | "duplicate" | "overwrite" }>();
  readonly close = output<void>();
  readonly importConflict = signal<"skip" | "duplicate" | "overwrite">("skip");
  readonly importConflictPrompt = signal<Record<string, unknown> | null>(null);
  private readonly prefillEffect = effect(() => {
    const prefill = this.initialCharacterName().trim();
    if (!prefill) return;
    this.tab.set("characters");
    this.editingCharacter.set({
      name: prefill,
      theme: "Custom",
      personality: "",
      background: "",
      roles: "",
      portrait: "",
      preset: "classic",
      overrides: {},
    });
  });
  onImportFile(event: Event): void {
    const input = event.target as HTMLInputElement;
    const file = input.files?.[0];
    input.value = "";
    if (!file) return;
    file.text().then(raw => {
      try {
        const parsed = JSON.parse(raw);
        if (parsed && typeof parsed === "object") {
          this.importConflictPrompt.set(parsed as Record<string, unknown>);
        } else {
          this.formError.set("Selected file is not a valid library pack JSON object.");
        }
      } catch {
        this.formError.set("Selected file could not be parsed as JSON.");
      }
    });
  }
  confirmImport(): void {
    const pack = this.importConflictPrompt();
    if (!pack) return;
    this.importConflictPrompt.set(null);
    this.importPack.emit({ pack, conflict: this.importConflict() });
  }
  readonly tab = signal<"characters" | "teams">("characters");
  setTab(tab: "characters" | "teams"): void {
    this.preview.stop();
    this.tab.set(tab);
  }
  ngOnDestroy(): void {
    this.preview.stop();
  }
  readonly search = signal("");
  readonly theme = signal("all");
  readonly selectedId = signal<string | null>(null);
  readonly editingCharacter = signal<CharacterDraft | null>(null);
  readonly editingTeam = signal<(Team & { name: string }) | null>(null);
  readonly formError = signal("");
  readonly themes = computed(() =>
    [
      ...new Set(this.library().characters.map((p) => p.theme || "Custom")),
    ].sort(),
  );
  readonly visibleCharacters = computed(() => {
    const query = this.search().trim().toLocaleLowerCase();
    return this.library().characters.filter(
      (p) =>
        (this.theme() === "all" || (p.theme || "Custom") === this.theme()) &&
        (!query ||
          [p.name, p.personality, p.background, ...(p.role_tags || [])]
            .join(" ")
            .toLocaleLowerCase()
            .includes(query)),
    );
  });
  readonly selected = computed(
    () =>
      this.visibleCharacters().find((p) => p.id === this.selectedId()) ??
      this.visibleCharacters()[0] ??
      null,
  );
  teamCharacters(team: Team) {
    return team.members
      .map((m) => this.library().characters.find((p) => p.id === m.id))
      .filter((p): p is Persona => !!p);
  }
  availableCharacters(team: Team) {
    return this.library().characters.filter(
      (p) => !team.members.some((m) => m.id === p.id),
    );
  }
  assignmentCount(id: string) {
    return this.agents().filter(
      (a) => a.agent_id === id && a.status !== "stale",
    ).length;
  }
  memberActiveCount(id: string) {
    return this.assignmentCount(id);
  }
  projectsUsing(id: string) {
    return this.projects()
      .filter((p) => p.teams?.includes(id))
      .map((p) => projectDisplayName(p.label, this.projects()));
  }
  aliasesFor(team: Team, id: string) {
    return team.members.find((m) => m.id === id)?.aliases.join(", ") ?? "";
  }
  patchAliases(team: Team, id: string, raw: string) {
    this.editingTeam.set({
      ...team,
      members: team.members.map((m) =>
        m.id === id
          ? {
              ...m,
              aliases: raw
                .split(",")
                .map((v) => v.trim())
                .filter(Boolean),
            }
          : m,
      ),
    });
  }
  addMember(team: Team, id: string) {
    if (id)
      this.editingTeam.set({
        ...team,
        members: [...team.members, { id, aliases: [] }],
      });
  }
  removeMember(team: Team, id: string) {
    this.editingTeam.set({
      ...team,
      members: team.members.filter((member) => member.id !== id),
    });
  }
  copyTeam(team: Team): Team {
    return {
      ...team,
      members: team.members.map((member) => ({
        ...member,
        aliases: [...member.aliases],
      })),
    };
  }
  characterName(id: string): string {
    return (
      this.library().characters.find((person) => person.id === id)?.name ?? id
    );
  }
  hasDraftMember(id: string): boolean {
    return !!this.editingTeam()?.members.some((member) => member.id === id);
  }
  toggleDraftMember(person: Persona): void {
    const draft = this.editingTeam();
    if (!draft) return;
    const members = draft.members.some((member) => member.id === person.id)
      ? draft.members.filter((member) => member.id !== person.id)
      : [...draft.members, { id: person.id, aliases: [] }];
    this.editingTeam.set({ ...draft, members });
  }
  completeSave(): void {
    this.preview.stop();
    this.editingCharacter.set(null);
    this.editingTeam.set(null);
    this.formError.set("");
  }
  patchTeamName(name: string) {
    const team = this.editingTeam();
    if (team) this.editingTeam.set({ ...team, name });
  }
  deleteTeam(team: Team) {
    if (
      window.confirm(
        "Delete " +
          team.name +
          " and remove it from all projects? Characters will be kept.",
      )
    ) {
      this.save.emit({ action: "delete-team", id: team.id });
    }
  }
  saveTeam(team: Team) {
    const draft = this.editingTeam();
    if (draft?.name.trim())
      this.save.emit({
        action: "team",
        id: team.id,
        name: draft.name.trim(),
        members: draft.members,
      });
  }
  private focusEditor() {
    setTimeout(() =>
      document
        .querySelector<HTMLInputElement>(
          "cc-character-library .edit-form input",
        )
        ?.focus(),
    );
  }
  newTeam() {
    this.focusEditor();
    this.setTab("teams");
    this.editingTeam.set({ id: "", name: "", builtin: false, members: [] });
  }
  createTeam(event: Event) {
    event.preventDefault();
    const d = this.editingTeam();
    if (d?.name.trim())
      this.save.emit({
        action: "team",
        name: d.name.trim(),
        members: d.members,
      });
  }
  duplicateTeam(team: Team) {
    this.focusEditor();
    this.editingTeam.set({
      ...team,
      id: "",
      name: team.name + " copy",
      builtin: false,
      members: team.members.map((m) => ({ ...m, aliases: [...m.aliases] })),
    });
  }
  newCharacter() {
    this.preview.stop();
    this.formError.set("");
    this.focusEditor();
    this.previewStatus.set("idle");
    this.previewReplay.set(0);
    this.editingCharacter.set({
      name: "",
      theme: "Custom",
      personality: "",
      background: "",
      roles: "",
      portrait: "",
      preset: "classic",
      overrides: {},
    });
  }
  editCharacter(person: Persona) {
    this.preview.stop();
    this.formError.set("");
    this.focusEditor();
    this.previewStatus.set("idle");
    this.previewReplay.set(0);
    this.editingCharacter.set({
      id: person.id,
      name: person.name,
      theme: person.theme || "Custom",
      personality: person.personality,
      background: person.background,
      roles: (person.role_tags || []).join(", "),
      portrait: "",
      preset: normalizePreset(person.animation?.preset),
      overrides: normalizeOverrides(person.animation?.overrides),
    });
  }
  patchCharacter(key: keyof CharacterDraft, value: string) {
    const d = this.editingCharacter();
    if (d) {
      if (key === "preset") this.preview.stop();
      this.editingCharacter.set({ ...d, [key]: value });
      if (
        key === "preset" &&
        ["done", "error"].includes(this.previewStatus()) &&
        !this.preview.running()
      )
        this.replayPreview();
    }
  }
  selectPreviewState(state: AnimationStatus): void {
    this.preview.stop();
    this.previewStatus.set(state);
  }
  playState(state: AnimationStatus): void {
    const sameState = this.previewStatus() === state;
    this.selectPreviewState(state);
    if (sameState) this.replayPreview();
  }
  toggleCustomizeAnimations(): void {
    this.customizeAnimations.update((value) => !value);
  }
  effectFor(state: AnimationStatus): string {
    const override = this.editingCharacter()?.overrides[state];
    return (
      override ??
      inheritedEffect(this.editingCharacter()?.preset ?? "classic", state).id
    );
  }
  setStateEffect(state: AnimationStatus, value: string): void {
    const draft = this.editingCharacter();
    if (!draft) return;
    this.preview.stop();
    const overrides = { ...draft.overrides };
    if (value === "inherit") delete overrides[state];
    else if (effectsFor(state).some(effect => effect.id === value)) overrides[state] = value;
    else return;
    this.editingCharacter.set({ ...draft, overrides });
    if (this.previewStatus() === state && (state === "done" || state === "error"))
      this.previewReplay.update((v) => v + 1);
  }
  resetStateEffect(state: AnimationStatus): void {
    this.setStateEffect(state, "inherit");
  }
  resetAllEffects(): void {
    const draft = this.editingCharacter();
    if (!draft) return;
    this.preview.stop();
    this.editingCharacter.set({ ...draft, overrides: {} });
    if (["done", "error"].includes(this.previewStatus())) this.replayPreview();
  }
  playPreviewSequence(kind: "lifecycle" | "error"): void {
    this.preview.start(kind);
  }
  togglePreviewPause(): void {
    this.preview.toggle();
  }
  async readPortrait(event: Event) {
    const file = (event.target as HTMLInputElement).files?.[0];
    if (!file) return;
    if (
      !["image/png", "image/jpeg"].includes(file.type) ||
      file.size > 2 * 1024 * 1024
    ) {
      this.formError.set("Choose a PNG or JPEG image up to 2 MiB.");
      return;
    }
    const data = await new Promise<string>((resolve) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result));
      reader.onerror = () => resolve("");
      reader.readAsDataURL(file);
    });
    if (!data) {
      this.formError.set("Could not read this image.");
      return;
    }
    this.formError.set("");
    this.patchCharacter("portrait", data);
  }
  saveCharacter(event: Event) {
    event.preventDefault();
    const d = this.editingCharacter();
    if (!d?.name.trim()) return;
    this.save.emit({
      action: "character",
      ...(d.id ? { id: d.id } : {}),
      name: d.name.trim(),
      theme: d.theme.trim() || "Custom",
      personality: d.personality.trim(),
      background: d.background.trim(),
      role_tags: d.roles
        .split(",")
        .map((v: string) => v.trim())
        .filter(Boolean),
      ...(d.portrait ? { portrait: d.portrait } : {}),
      animation: {
        preset: normalizePreset(d.preset),
        ...(Object.keys(d.overrides).length ? { overrides: d.overrides } : {}),
      },
    });
    this.preview.stop();
    this.editingCharacter.set(null);
  }
  replayPreview() {
    this.preview.stop();
    this.previewReplay.update((value) => value + 1);
  }
  cancelCharacterEdit(): void {
    this.preview.stop();
    this.editingCharacter.set(null);
    this.previewStatus.set("idle");
  }
}
