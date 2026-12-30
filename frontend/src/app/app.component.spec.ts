import { TestBed } from "@angular/core/testing";
import { HttpClient } from "@angular/common/http";
import { of } from "rxjs";
import { AppComponent } from "./app.component";
import {
  AgentStoreService,
  AgentStreamService,
  RosterConfigService,
} from "./services";
import { Persona } from "./models";

describe("Commons dashboard", () => {
  const people: Persona[] = [
    {
      id: "01",
      name: "Mira",
      avatar: "/media/01",
      personality: "Curious",
      background: "A patient guide.",
      role_tags: ["Guide"],
    },
    {
      id: "02",
      name: "Sol",
      avatar: "/media/02",
      personality: "Thoughtful",
      background: "A careful observer.",
      role_tags: ["Observer"],
    },
  ];
  beforeEach(() =>
    TestBed.configureTestingModule({
      imports: [AppComponent],
      providers: [
        {
          provide: HttpClient,
          useValue: {
            get: (url: string) =>
              of(
                url === "/api/roster/active"
                  ? { active: "classic", choices: ["classic", "pavilion"] }
                  : url === "/api/roster"
                  ? people
                  : url === "/api/diagnostics"
                    ? { warnings: [] }
                    : url === "/api/agents"
                      ? []
                      : { stale_timeout: 120, history_cap: 100, replay: false },
              ),
            put: () => of(people),
            post: () => of({}),
          },
        },
      ],
    }),
  );
  it("keeps distinct tool calls at the same timestamp and clears the active tool", () => {
    const store = TestBed.inject(AgentStoreService);
    const item = {
      workspace: "project", runtime_id: "worker", agent_id: "01",
      ts: "2026-01-01T00:00:00Z", turn_count: 1, current_task: "Inspect",
    };
    for (const tool of ["search", "shell", "shell"]) {
      store.merge({ ...item, status: "tool", tool });
    }
    store.merge({ ...item, status: "thinking" });
    const live = store.live()["project:worker"];
    expect(live.tool).toBeUndefined();
    expect(live.history?.map(event => event.tool)).toEqual(["search", "shell", undefined]);
  });

  it("keeps sprite, custom URL and versioned fallback resolution on animated cards", () => {
    const fixture = TestBed.createComponent(AppComponent);
    fixture.detectChanges();
    const app = fixture.componentInstance;
    app.store.setRoster([
      { ...people[0], avatar_sprite: "/sprite.png", avatar_url: "/custom.png" },
      { ...people[1], custom: true, avatar_url: "/custom.png", animation: { preset: "cosmic" } },
      { ...people[0], id: "extra character", avatar: "", avatar_version: "2" },
    ]);
    fixture.detectChanges();
    const images = fixture.nativeElement.querySelectorAll("app-animated-avatar img") as NodeListOf<HTMLImageElement>;
    expect(images[1].closest(".preset-cosmic")).toBeTruthy();
    expect(images[0].closest(".preset-classic")).toBeTruthy();
    expect(Array.from(images, image => image.getAttribute("src"))).toEqual([
      "/sprite.png", "/custom.png", "/media/extra%20character?v=2",
    ]);
  });

  it("shows two IntelliJ conversations separately from seven workers and unused portraits", () => {
    const fixture = TestBed.createComponent(AppComponent);
    fixture.detectChanges();
    const app = fixture.componentInstance;
    const personas = Array.from({length: 8}, (_, i) => ({
      ...people[0], id: String(i+1), name: i === 2 ? "Sprout" : "Character " + (i+1),
    }));
    app.workspacePayload.set({
      replay: false, choices: ["pavilion"], default_roster: "pavilion",
      projects: [{id: "project", label: "project", roster: "pavilion", inherits: true,
        active: 2, available: true, personas}],
    });
    fixture.detectChanges();
    const cards = () => fixture.nativeElement.querySelectorAll(".card").length;
    expect(cards()).toBe(0);
    const toggle = fixture.nativeElement.querySelector('[aria-controls="project-settings"]');
    expect(toggle.getAttribute("aria-expanded")).toBe("true");
    expect(fixture.nativeElement.querySelector(".project-add")).toBeTruthy();
    toggle.click();
    fixture.detectChanges();
    expect(toggle.getAttribute("aria-expanded")).toBe("false");
    expect(fixture.nativeElement.querySelector("#project-settings").hidden).toBe(true);
    toggle.click();
    fixture.detectChanges();
    expect(fixture.nativeElement.querySelector(".project-add")).toBeTruthy();
    app.store.replaceLive(Array.from({length: 9}, (_, i) => ({
      agent_id: i === 8 ? "overflow-1" : String(i+1),
      runtime_id: "thread-" + i, workspace: "project", is_subagent: i !== 0 && i !== 2,
      agent_nickname: i === 2 ? "Sprout" : undefined,
      thread_title: i === 0 ? "Project setup" : undefined,
      status: i === 0 || i === 7 ? "thinking" : "stale", current_task: "", ts: "", turn_count: 1,
    })));
    fixture.detectChanges();
    expect(cards()).toBe(2);
    expect(app.rows()).toHaveLength(2);
    expect(fixture.nativeElement.textContent).toContain("Sprout");
    const subtitles = () => Array.from(
      fixture.nativeElement.querySelectorAll(".card .agent-identity") as NodeListOf<HTMLElement>,
      el => el.textContent.trim(),
    );
    expect(subtitles()).toEqual(["Project setup"]);
    const sprout = app.store.live()["project:thread-2"];
    app.store.merge({ ...sprout, thread_title: "Sprout" });
    fixture.detectChanges();
    expect(subtitles()).toEqual(["Project setup"]);
    app.store.merge({ ...sprout, thread_title: "sprout" });
    fixture.detectChanges();
    expect(subtitles()).toContain("sprout");
    expect(fixture.nativeElement.querySelector("cc-agent-visibility")).toBeTruthy();
    expect(fixture.nativeElement.querySelector(".filter-group")).toBeNull();
    expect(fixture.nativeElement.querySelector(".roster").textContent).not.toContain("stale");
    app.store.replaceLive(Object.values(app.store.live()).filter(a => a.agent_id !== "4"));
    const available = app.alternatives(personas[1], "project").map(p => p.id);
    expect(available).toContain("4");
    expect(available).not.toContain("1");
    expect(available).not.toContain("3");
  });
  it("opens a character library instead of global roster controls", () => {
    const fixture = TestBed.createComponent(AppComponent);
    fixture.detectChanges();
    const host = fixture.nativeElement;
    expect(host.querySelector("cc-roster-picker")).toBeNull();
    expect(host.textContent).not.toContain("Reload roster");
    host.querySelector(".library-toggle").click();
    fixture.detectChanges();
    expect(host.querySelector("cc-character-library")).toBeTruthy();
    fixture.componentInstance.escape();
    fixture.detectChanges();
    expect(host.querySelector("cc-character-library")).toBeNull();
  });
  it("renders semantic landmarks, a roster and labeled filter controls", () => {
    const fixture = TestBed.createComponent(AppComponent);
    fixture.detectChanges();
    expect(fixture.nativeElement.querySelector("main")).toBeTruthy();
    expect(
      fixture.nativeElement.querySelector(
        'nav[aria-label="Project and agent controls"]',
      ),
    ).toBeTruthy();
    expect(fixture.nativeElement.querySelectorAll(".card").length).toBe(2);
    expect(
      fixture.nativeElement.querySelector('select[aria-label="Filter by project"]'),
    ).toBeTruthy();
  });
  it("opens and dismisses the inspector with Escape", () => {
    const fixture = TestBed.createComponent(AppComponent);
    fixture.detectChanges();
    const store = TestBed.inject(AgentStoreService);
    store.setRoster(people);
    store.merge({
      agent_id: "02",
      runtime_id: "thread-sol",
      workspace: "project",
      status: "thinking",
      current_task: "Review",
      turn_count: 1,
      ts: "2026-01-01T00:00:00Z",
      read_only: true,
    });
    fixture.detectChanges();
    fixture.nativeElement.querySelector(".card-open").click();
    fixture.detectChanges();
    expect(fixture.nativeElement.querySelector('[role="dialog"]')).toBeTruthy();
    document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }));
    fixture.detectChanges();
    expect(fixture.nativeElement.querySelector('[role="dialog"]')).toBeNull();
  });
  it("labels tool activity as Using Tool on the card and in its details", () => {
    const fixture = TestBed.createComponent(AppComponent);
    fixture.detectChanges();
    const store = TestBed.inject(AgentStoreService);
    store.setRoster(people);
    store.merge({
      agent_id: "01",
      runtime_id: "tool-thread",
      workspace: "project",
      status: "tool",
      current_task: "Using exec",
      turn_count: 1,
      ts: "2026-01-01T00:00:00Z",
    });
    fixture.detectChanges();
    const card = fixture.nativeElement.querySelector(".card");
    expect(card.querySelector(".state-line").textContent).toContain("Using Tool");
    card.querySelector(".card-open").click();
    fixture.detectChanges();
    expect(fixture.nativeElement.querySelector('[role="dialog"] .runtime-grid').textContent)
      .toContain("Using Tool");
  });
  it("separates reported capabilities and prompt traits from the demo biography", () => {
    const fixture = TestBed.createComponent(AppComponent);
    fixture.detectChanges();
    const store = TestBed.inject(AgentStoreService);
    store.setRoster(people);
    store.merge({
      agent_id: "01",
      runtime_id: "writer",
      workspace: "project",
      status: "thinking",
      current_task: "Implement",
      turn_count: 1,
      ts: "2026-01-01T00:00:00Z",
      read_only: false,
      agent_role: "Builder",
    });
    store.merge({
      agent_id: "02",
      runtime_id: "restricted",
      workspace: "project",
      status: "thinking",
      current_task: "Inspect",
      turn_count: 1,
      ts: "2026-01-01T00:00:00Z",
      read_only: true,
      agent_role: "Reviewer",
      prompt_profile: {roles: ["Developer"], specialties: ["Python"], characteristics: ["Meticulous"]},
      history: [{ts: "2026-01-01T00:00:00Z", tool: "exec_command"}],
    });
    store.merge({
      agent_id: "unmapped",
      runtime_id: "unmapped-thread",
      workspace: "project",
      status: "thinking",
      current_task: "Inspect",
      turn_count: 1,
      ts: "2026-01-01T00:00:00Z",
    });
    fixture.detectChanges();
    const app = fixture.componentInstance;
    const cards = fixture.nativeElement.querySelectorAll(".card");
    expect(cards[0].textContent).toContain("Builder");
    expect(cards[0].textContent).not.toContain("Guide");
    expect(cards[0].textContent).not.toContain("READ ONLY");
    expect(cards[1].textContent).toContain("READ ONLY");
    expect(cards[1].textContent).not.toContain("Observer");
    expect(cards[1].textContent).not.toContain("Reviewer");
    expect(app.agentBadge(store.live()["project:unmapped-thread"])).toBe("");

    cards[1].querySelector(".card-open").click();
    fixture.detectChanges();
    const dialog = () => fixture.nativeElement.querySelector('[role="dialog"]').textContent;
    for (const value of ["Reviewer", "READ ONLY", "exec_command", "Developer", "Python", "Meticulous"]) {
      expect(dialog()).toContain(value);
    }
    expect(dialog()).not.toContain("Observer");
    expect(dialog()).not.toContain("Thoughtful");
    fixture.nativeElement.querySelector('[role="dialog"] button[aria-label="Close Pavilion Notes"]').click();
    fixture.detectChanges();

    store.merge({
      agent_id: "02",
      runtime_id: "restricted",
      workspace: "project",
      status: "thinking",
      current_task: "Inspect",
      turn_count: 1,
      ts: "2026-01-01T00:00:01Z",
      read_only: false,
    });
    fixture.detectChanges();
    expect(cards[1].textContent).toContain("Reviewer");
    expect(cards[1].textContent).not.toContain("Observer");
    expect(cards[1].textContent).not.toContain("READ ONLY");

    store.merge({
      agent_id: "02",
      runtime_id: "restricted",
      workspace: "project",
      status: "thinking",
      current_task: "Inspect",
      turn_count: 1,
      ts: "2026-01-01T00:00:02Z",
    });
    fixture.detectChanges();
    expect(cards[1].textContent).not.toContain("READ ONLY");
    expect(cards[1].textContent).not.toContain("Observer");
    expect(store.live()["project:restricted"].read_only).toBeNull();
    cards[1].querySelector(".card-open").click();
    app.workspacePayload.set({replay: true, projects: [], choices: [], default_roster: "classic"});
    fixture.detectChanges();
    expect(dialog()).toContain("Observer");
    expect(dialog()).toContain("Thoughtful");
    expect(dialog()).not.toContain("Meticulous");
  });
  it("hides unique project suffixes while retaining identifiers in tooltips and values", () => {
    const fixture = TestBed.createComponent(AppComponent);
    fixture.detectChanges();
    const app = fixture.componentInstance;
    const labels = [
      "orchard · a1b2c3d4e5f60708",
      "garden · 1111111111111111",
      "garden · 2222222222222222",
    ];
    const projects = labels.map((label, index) => ({
      id: `project-${index}`,
      label,
      roster: "classic",
      active: 1,
      available: true,
      inherits: true,
      personas: people,
    }));
    app.workspacePayload.set({
      replay: false,
      choices: ["classic"],
      default_roster: "classic",
      projects,
    });
    app.store.replaceLive(labels.map((workspace, index) => ({
      agent_id: "01",
      runtime_id: `thread-${index}`,
      workspace,
      status: "thinking",
      current_task: "Working",
      turn_count: 1,
      ts: "2026-01-01T00:00:00Z",
    })));
    fixture.detectChanges();

    const focusButtons = Array.from(
      fixture.nativeElement.querySelectorAll(".project-focus") as NodeListOf<HTMLElement>,
    );
    expect(focusButtons.map(button => button.querySelector("b")?.textContent?.trim())).toEqual([
      "orchard", "garden · 1111111111111111", "garden · 2222222222222222",
    ]);
    expect(focusButtons.map(button => button.title)).toEqual(labels);
    for (const button of focusButtons.slice(1)) {
      const row = button.closest(".project-row")!;
      for (const control of row.querySelectorAll("button, select")) {
        expect(control.getAttribute("aria-label") ?? control.textContent).toContain(button.title);
      }
    }

    const projectOptions = Array.from(
      fixture.nativeElement.querySelectorAll('select[aria-label="Filter by project"] option') as NodeListOf<HTMLOptionElement>,
    );
    const sortedLabels = [...labels].sort();
    expect(projectOptions.map(option => option.value)).toEqual(["all", ...sortedLabels]);
    expect(projectOptions.map(option => option.textContent?.trim())).toEqual([
      "All projects",
      "garden · 1111111111111111 (1 active)",
      "garden · 2222222222222222 (1 active)",
      "orchard (1 active)",
    ]);
    expect(projectOptions.slice(1).map(option => option.title)).toEqual(sortedLabels);

    const toggles = Array.from(
      fixture.nativeElement.querySelectorAll(".project-card-toggle") as NodeListOf<HTMLButtonElement>,
    );
    expect(toggles.map(button => button.getAttribute("aria-expanded"))).toEqual(["false", "false", "false"]);
    expect(toggles.map(button => button.querySelector(".project-card-name")?.textContent?.trim())).toEqual([
      "orchard", "garden · 1111111111111111", "garden · 2222222222222222",
    ]);
    expect(toggles.map(button => button.querySelector<HTMLElement>(".project-card-name")?.title)).toEqual(labels);
    toggles.forEach(button => button.click());
    fixture.detectChanges();

    const cardProjects = Array.from(
      fixture.nativeElement.querySelectorAll(".card .workspace") as NodeListOf<HTMLElement>,
    );
    expect(cardProjects.map(project => project.textContent?.trim())).toEqual([
      "orchard", "garden · 1111111111111111", "garden · 2222222222222222",
    ]);
    expect(cardProjects.map(project => project.title)).toEqual(labels);
  });

  it("supports expandable project cards with previews, overflow counts, independent expansion and Pavilion Notes", () => {
    const fixture = TestBed.createComponent(AppComponent);
    fixture.detectChanges();
    const app = fixture.componentInstance;
    const teamPersonas = Array.from({ length: 6 }, (_, i) => ({
      ...people[0],
      id: `classic:${i + 1}`,
      name: `Agent ${i + 1}`,
    }));
    app.workspacePayload.set({
      replay: false,
      choices: ["classic"],
      default_roster: "classic",
      library: {
        characters: teamPersonas,
        teams: [
          { id: "classic", name: "Classic", builtin: true, members: teamPersonas.map(p => ({ id: p.id, aliases: [] })) },
        ],
      },
      projects: [
        { id: "alpha", label: "alpha", roster: "classic", teams: ["classic"], active: 0, available: true, inherits: false, personas: teamPersonas },
        { id: "beta", label: "beta", roster: "", teams: [], active: 0, available: true, inherits: false, personas: teamPersonas },
      ],
    });
    app.store.replaceLive([
      ...Array.from({ length: 5 }, (_, i) => ({
        agent_id: `classic:${i + 1}`,
        runtime_id: `alpha-${i + 1}`,
        workspace: "alpha",
        status: i < 2 ? ("thinking" as const) : ("idle" as const),
        current_task: `Task ${i + 1}`,
        turn_count: i + 1,
        ts: "2026-01-01T00:00:00Z",
      })),
      {
        agent_id: "overflow-worker",
        runtime_id: "alpha-worker-1",
        workspace: "alpha",
        is_subagent: true,
        status: "tool" as const,
        current_task: "Background job",
        turn_count: 1,
        ts: "2026-01-01T00:00:00Z",
      },
    ]);
    fixture.detectChanges();

    const cards = Array.from(fixture.nativeElement.querySelectorAll(".project-card") as NodeListOf<HTMLElement>);
    expect(cards).toHaveLength(2);

    const alphaToggle = cards[0].querySelector(".project-card-toggle") as HTMLButtonElement;
    const betaToggle = cards[1].querySelector(".project-card-toggle") as HTMLButtonElement;
    const alphaPanel = fixture.nativeElement.querySelector("#" + alphaToggle.getAttribute("aria-controls")!) as HTMLElement;
    const betaPanel = fixture.nativeElement.querySelector("#" + betaToggle.getAttribute("aria-controls")!) as HTMLElement;

    expect(alphaToggle.getAttribute("aria-expanded")).toBe("false");
    expect(betaToggle.getAttribute("aria-expanded")).toBe("false");
    expect(alphaPanel.hidden).toBe(true);
    expect(betaPanel.hidden).toBe(true);

    // Alpha shows team name, active count, 4 preview chips with text statuses, +1 more and +1 worker
    expect(alphaToggle.textContent).toContain("Classic");
    expect(alphaToggle.textContent).toContain("2 active");
    expect(alphaToggle.querySelectorAll(".preview-chip").length).toBe(4);
    expect(alphaToggle.querySelector(".preview-status")?.textContent?.trim().toLowerCase()).toBe("thinking");
    expect(alphaToggle.textContent).toContain("+1 more");
    expect(alphaToggle.textContent).toContain("+1 worker");

    // Idle project beta stays visible with No team and Idle message
    expect(betaToggle.textContent).toContain("No team");
    expect(betaToggle.textContent).toContain("Idle");
    expect(betaToggle.textContent).toContain("No detected conversations yet");

    // Expand both independently
    alphaToggle.click();
    betaToggle.click();
    fixture.detectChanges();
    expect(alphaToggle.getAttribute("aria-expanded")).toBe("true");
    expect(betaToggle.getAttribute("aria-expanded")).toBe("true");
    expect(alphaPanel.hidden).toBe(false);
    expect(betaPanel.hidden).toBe(false);
    expect(alphaPanel.querySelectorAll(".card").length).toBe(5);
    expect(alphaPanel.textContent).toContain("1 background worker hidden");

    // Telemetry updates preserve expansion state
    app.store.merge({
      agent_id: "classic:1",
      runtime_id: "alpha-1",
      workspace: "alpha",
      status: "tool",
      current_task: "Running tests",
      turn_count: 2,
      ts: "2026-01-01T00:00:05Z",
    });
    fixture.detectChanges();
    expect(alphaToggle.getAttribute("aria-expanded")).toBe("true");
    expect(betaToggle.getAttribute("aria-expanded")).toBe("true");
    expect(alphaPanel.textContent).toContain("Running tests");

    // Open Pavilion Notes from inside an expanded project card
    const firstAgentCard = alphaPanel.querySelector(".card-open") as HTMLButtonElement;
    firstAgentCard.click();
    fixture.detectChanges();
    expect(fixture.nativeElement.querySelector('[role="dialog"]')).toBeTruthy();
    document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }));
    fixture.detectChanges();
    expect(fixture.nativeElement.querySelector('[role="dialog"]')).toBeNull();

    // Project selector switches to focused single-project view
    app.workspaceFilter.set("alpha");
    fixture.detectChanges();
    expect(fixture.nativeElement.querySelector(".project-cards")).toBeNull();
    expect(fixture.nativeElement.querySelectorAll(".card").length).toBe(5);
  });
});

describe("AgentStoreService", () => {
  it("merges live state immutably and computes active/read-only and overflow slices", () => {
    const store = new AgentStoreService();
    const p: Persona = {
      id: "a",
      name: "A",
      avatar: "",
      personality: "",
      background: "",
      role_tags: [],
    };
    store.setRoster([p]);
    store.merge({
      agent_id: "a",
      runtime_id: "thread",
      workspace: "project",
      status: "tool",
      current_task: "Review",
      turn_count: 2,
      ts: "2026-01-01T00:00:00Z",
    });
    store.merge({
      agent_id: "overflow-1",
      runtime_id: "thread-2",
      workspace: "project",
      status: "idle",
      current_task: "",
      turn_count: 0,
      ts: "2026-01-01T00:00:00Z",
    });
    expect(store.activeAgents().length).toBe(1);
    expect(store.readOnlyAgents().length).toBe(0);
    expect(store.byStatus()["tool"].length).toBe(1);
    expect(store.live()["project:thread"].current_task).toBe("Review");
    expect(store.agents().length).toBe(2);
  });
});

describe("AgentStreamService", () => {
  it("starts disconnected and can close safely", () => {
    const stream = new AgentStreamService();
    expect(stream.connected()).toBe(false);
    stream.close();
    expect(stream.connected()).toBe(false);
  });
});
