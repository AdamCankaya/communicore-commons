import { TestBed } from "@angular/core/testing";
import { HttpClient } from "@angular/common/http";
import { of } from "rxjs";
import { vi } from "vitest";
import { AppComponent } from "./app.component";
import { RosterConfigService } from "./services";
import { Persona, Project } from "./models";

describe("Project AGENTS.md guide display", () => {
  const atlas: Persona = {
    id: "basil-01",
    name: "Atlas",
    theme: "BASIL",
    avatar: "basil-atlas.png",
    avatar_url: "/media/basil-01",
    personality: "Evidence-first and thorough.",
    background: "Curates clinical cohort definitions.",
    role_tags: ["A"],
    guide_role: "Data Acquisition & Clinical Endpoints",
    guide_source: "agents.md",
  };
  const project: Project = {
    id: "phd-id",
    label: "PhDNeural · abcd1234",
    teams: ["basil"],
    roster: "basil",
    active: 1,
    available: true,
    inherits: false,
    personas: [atlas],
    guide: {
      filename: "agents.md",
      entries_found: 8,
      matched_count: 8,
      unmatched_names: [],
      matched_teams: ["basil"],
    },
  };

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
                  ? { active: "classic", choices: ["classic", "basil"] }
                  : url === "/api/diagnostics"
                    ? { warnings: [] }
                    : url === "/api/roster"
                      ? [atlas]
                      : url === "/api/agents"
                        ? [
                            {
                              agent_id: "basil-01",
                              runtime_id: "thread-atlas",
                              workspace: project.label,
                              status: "thinking",
                              current_task: "Reviewing endpoints",
                              turn_count: 2,
                              ts: "2026-12-29T12:00:00Z",
                              read_only: null,
                            },
                          ]
                        : url === "/api/workspaces"
                          ? {
                              replay: false,
                              choices: ["classic", "basil"],
                              default_roster: "classic",
                              projects: [project],
                              library: {
                                characters: [atlas],
                                teams: [{ id: "basil", name: "BASIL", builtin: true, members: [] }],
                              },
                            }
                          : { stale_timeout: 120, history_cap: 100, replay: false },
              ),
            put: () => of([]),
            post: () => of({}),
          },
        },
      ],
    }),
  );

  it("shows the guide badge, card role, and Pavilion Notes project guide without fabricating read-only access", () => {
    const fixture = TestBed.createComponent(AppComponent);
    fixture.detectChanges();
    const el = fixture.nativeElement as HTMLElement;

    const badge = el.querySelector(".project-guide-badge");
    expect(badge?.textContent?.trim()).toBe("agents.md · 8/8 mapped");

    const card = el.querySelector(".card-open") as HTMLButtonElement;
    expect(card.querySelector(".guide-role")?.textContent?.trim()).toBe(
      "Data Acquisition & Clinical Endpoints",
    );
    expect(card.querySelector(".role")).toBeNull();

    card.click();
    fixture.detectChanges();
    const drawerText = el.querySelector(".drawer")?.textContent ?? "";
    expect(drawerText).toContain("PROJECT GUIDE");
    expect(drawerText).toContain("agents.md");
    expect(drawerText).toContain("Role · Data Acquisition & Clinical Endpoints");
    expect(drawerText).toContain("Specialties · A");
    expect(drawerText).toContain("Personality · Evidence-first and thorough.");
    expect(drawerText).toContain("Background · Curates clinical cohort definitions.");
    expect(drawerText).toContain("AGENT CAPABILITIES");
    expect(drawerText).toContain("File access · Not reported");
    fixture.destroy();
  });

  it("shows unreadable guide warnings and announces mapped counts when adding a project", () => {
    const fixture = TestBed.createComponent(AppComponent);
    fixture.detectChanges();
    const app = fixture.componentInstance;
    const api = TestBed.inject(RosterConfigService);

    expect(
      app.guideLabel({ filename: "AGENTS.md", error: "AGENTS.md exceeds the 256 KiB limit." }),
    ).toBe("AGENTS.md · unreadable");
    expect(
      app.guideTooltip({
        filename: "agents.md",
        entries_found: 2,
        matched_count: 1,
        unmatched_names: ["UnknownBot"],
      }),
    ).toBe("Unmatched in agents.md: UnknownBot");

    vi.spyOn(api, "addWorkspace").mockReturnValue(
      of({
        replay: false,
        choices: ["basil"],
        default_roster: "classic",
        projects: [project],
      }),
    );
    const form = fixture.nativeElement.querySelector(".project-add") as HTMLFormElement;
    const input = form.querySelector('input[type="text"]') as HTMLInputElement;
    input.value = "C:\\PhDNeural";
    form.dispatchEvent(new Event("submit"));
    fixture.detectChanges();
    expect(app.projectMessage()).toBe("Project added. Mapped 8 characters from agents.md.");
    fixture.destroy();
  });

  it("formats truthful Codex role and file access fallbacks without fabricating read-only badges", () => {
    const fixture = TestBed.createComponent(AppComponent);
    fixture.detectChanges();
    const app = fixture.componentInstance;
    const base = {
      agent_id: "basil-01",
      runtime_id: "t1",
      workspace: project.label,
      status: "thinking" as const,
      current_task: "Checking",
      turn_count: 1,
      ts: "2026-12-29T12:00:00Z",
    };

    expect(app.codexRoleLabel({ persona: atlas, live: { ...base, agent_role: "worker" } })).toBe("worker");
    expect(app.codexRoleLabel({ persona: atlas, live: { ...base, is_subagent: true } })).toBe(
      "Subagent (role not reported)",
    );
    expect(
      app.codexRoleLabel({
        persona: atlas,
        live: { ...base, prompt_profile: { roles: ["Researcher"] } },
      }),
    ).toBe("Researcher (inferred from prompt)");
    expect(app.codexRoleLabel({ persona: atlas, live: base })).toBe(
      "Top-level session · Data Acquisition & Clinical Endpoints (from agents.md)",
    );
    expect(
      app.codexRoleLabel({
        persona: { ...atlas, guide_role: undefined },
        live: { ...base, session_source: "VS Code" },
      }),
    ).toBe("Top-level VS Code session");

    expect(
      app.fileAccessLabel({
        ...base,
        read_only: false,
        sandbox_mode: "danger-full-access",
        network_access: true,
        approval_policy: "on-request",
      }),
    ).toBe("Full access sandbox · network on · approval: on-request");
    expect(
      app.fileAccessLabel({
        ...base,
        read_only: null,
        history: [{ ts: "2026-12-29T12:00:00Z", tool: "apply_patch" }],
      }),
    ).toBe("Not reported (edit tool observed)");
    expect(app.agentBadge({ ...base, read_only: null, sandbox_mode: "restricted" })).toBe("");
    fixture.destroy();
  });
});
