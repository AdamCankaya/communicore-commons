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
      read_only: true,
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
  it("offers both built-in rosters and announces a session change", () => {
    const fixture = TestBed.createComponent(AppComponent);
    fixture.detectChanges();
    const picker: HTMLSelectElement = fixture.nativeElement.querySelector("cc-roster-picker select");
    expect(Array.from(picker.options, option => option.text)).toEqual(["Classic", "Pavilion Crew"]);
    picker.value = "pavilion";
    picker.dispatchEvent(new Event("change"));
    fixture.detectChanges();
    expect(fixture.nativeElement.textContent).toContain("Pavilion Crew roster active");
  });
  it("renders semantic landmarks, a roster and labeled filter controls", () => {
    const fixture = TestBed.createComponent(AppComponent);
    fixture.detectChanges();
    expect(fixture.nativeElement.querySelector("main")).toBeTruthy();
    expect(
      fixture.nativeElement.querySelector(
        'nav[aria-label="Filter characters"]',
      ),
    ).toBeTruthy();
    expect(fixture.nativeElement.querySelectorAll(".card").length).toBe(2);
    expect(
      fixture.nativeElement.querySelector('[aria-pressed="true"]'),
    ).toBeTruthy();
  });
  it("filters read-only characters and opens and dismisses the inspector with Escape", () => {
    const fixture = TestBed.createComponent(AppComponent);
    fixture.detectChanges();
    const store = TestBed.inject(AgentStoreService);
    store.setRoster(people);
    fixture.detectChanges();
    const filters = fixture.nativeElement.querySelectorAll(
      ".filter-group button",
    );
    filters[2].click();
    fixture.detectChanges();
    expect(fixture.nativeElement.querySelectorAll(".card").length).toBe(1);
    expect(fixture.nativeElement.textContent).toContain("Sol");
    filters[0].click();
    fixture.detectChanges();
    fixture.nativeElement.querySelector(".card-open").click();
    fixture.detectChanges();
    expect(fixture.nativeElement.querySelector('[role="dialog"]')).toBeTruthy();
    document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }));
    fixture.detectChanges();
    expect(fixture.nativeElement.querySelector('[role="dialog"]')).toBeNull();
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
      read_only: true,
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
    expect(store.readOnlyAgents().length).toBe(1);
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
