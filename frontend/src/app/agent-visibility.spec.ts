import { TestBed } from "@angular/core/testing";
import { AgentVisibilityComponent, AgentVisibilityService } from "./agent-visibility";
import { Live, Project } from "./models";

describe("AgentVisibilityService", () => {
  const project: Project = {
    id: "project-hash", label: "Orchard", roster: "classic", active: 1,
    available: true, inherits: true, personas: [],
  };
  const thread = (runtime_id: string, extra: Partial<Live> = {}): Live => ({
    runtime_id, agent_id: runtime_id, workspace: "Orchard", status: "thinking",
    current_task: "", turn_count: 0, ts: "", ...extra,
  });

  beforeEach(() => {
    localStorage.clear();
    TestBed.resetTestingModule();
  });

  it("defaults to top-level IDE conversations and uses open state when supplied", () => {
    const service = TestBed.inject(AgentVisibilityService);
    expect(service.visible(thread("parent"), project)).toBe(true);
    expect(service.visible(thread("worker", { is_subagent: true }), project)).toBe(false);
    expect(service.visible(thread("closed", { ide_open: false }), project)).toBe(false);
    expect(service.visible(thread("open", { ide_open: true, is_subagent: true }), project)).toBe(false);
    expect(service.visible(thread("other", { workspace: "Other" }), project)).toBe(false);
  });

  it("persists per-project modes and selected runtime IDs without names", () => {
    const service = TestBed.inject(AgentVisibilityService);
    service.setMode(project.id, "selected");
    service.setSelected(project.id, "thread-1", true);
    expect(service.visible(thread("thread-1", { agent_nickname: "private conversation title" }), project)).toBe(true);
    expect(service.visible(thread("thread-2"), project)).toBe(false);
    expect(localStorage.getItem("communicore.agent-visibility.v1")).not.toContain("private conversation title");
    TestBed.resetTestingModule();
    const restored = TestBed.inject(AgentVisibilityService);
    expect(restored.visible(thread("thread-1"), project)).toBe(true);
    expect(restored.visible(thread("thread-2"), project)).toBe(false);
    const other = { ...project, id: "other-project" };
    expect(restored.mode(other.id)).toBe("ide");
  });

  it("shows workers only in all activity or when explicitly selected", () => {
    const service = TestBed.inject(AgentVisibilityService);
    const worker = thread("worker", { is_subagent: true });
    expect(service.visible(worker, project)).toBe(false);
    service.setMode(project.id, "all");
    expect(service.visible(worker, project)).toBe(true);
    service.setMode(project.id, "selected");
    service.setSelected(project.id, worker.runtime_id, true);
    expect(service.visible(worker, project)).toBe(true);
    service.setSelected(project.id, worker.runtime_id, false);
    expect(service.visible(worker, project)).toBe(false);
  });

  it("handles invalid and unavailable local storage", () => {
    localStorage.setItem("communicore.agent-visibility.v1", "{bad");
    const service = TestBed.inject(AgentVisibilityService);
    expect(service.mode(project.id)).toBe("ide");
  });
});

describe("AgentVisibilityComponent", () => {
  beforeEach(() => localStorage.clear());

  it("renders accessible per-project modes and checkboxes", () => {
    const fixture = TestBed.createComponent(AgentVisibilityComponent);
    fixture.componentRef.setInput("projects", [{
      id: "project-hash", label: "Orchard", roster: "classic", active: 1,
      available: true, inherits: true, personas: [],
    }]);
    fixture.componentRef.setInput("agents", [{
      runtime_id: "thread-1", agent_id: "01", workspace: "Orchard",
      status: "tool", current_task: "", turn_count: 1, ts: "",
      thread_title: "Build the orchard dashboard",
    }]);
    fixture.componentRef.setInput("projectFilter", "all");
    fixture.detectChanges();
    const button = fixture.nativeElement.querySelector("button");
    expect(fixture.nativeElement.textContent).toContain("Open tab data unavailable");
    expect(button.getAttribute("aria-expanded")).toBe("false");
    button.click();
    fixture.detectChanges();
    expect(button.getAttribute("aria-expanded")).toBe("true");
    expect(fixture.nativeElement.textContent).toContain("IDE conversations");
    const mode = Array.from(fixture.nativeElement.querySelectorAll('input[type="radio"]'))
      .find((radio: any) => radio.value === "selected") as HTMLInputElement;
    mode.click();
    fixture.detectChanges();
    expect(fixture.nativeElement.textContent).toContain("Using Tool");
    expect(fixture.nativeElement.textContent).toContain("Build the orchard dashboard");
    const checkbox = fixture.nativeElement.querySelector('input[type="checkbox"]') as HTMLInputElement;
    checkbox.click();
    fixture.detectChanges();
    expect(checkbox.checked).toBe(true);
    fixture.componentRef.setInput("agents", [
      { ...fixture.componentInstance.agents()[0], status: "stale" },
    ]);
    fixture.detectChanges();
    expect(fixture.nativeElement.textContent).toContain("Idle");
  });
});
