import { TestBed } from "@angular/core/testing";
import { HttpClient } from "@angular/common/http";
import { of, throwError } from "rxjs";
import { vi } from "vitest";
import { AppComponent } from "./app.component";
import { RosterConfigService } from "./services";

describe("Monitored project folder browser", () => {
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
                  ? {
                      active: "classic",
                      choices: ["classic"],
                      default_roster: "classic",
                    }
                  : url === "/api/diagnostics"
                    ? { warnings: [] }
                    : url === "/api/agents" || url === "/api/roster"
                      ? []
                      : url === "/api/workspaces"
                        ? {
                            replay: false,
                            choices: ["classic"],
                            default_roster: "classic",
                            projects: [],
                            library: {
                              characters: [],
                              teams: [
                                {
                                  id: "review",
                                  name: "Review crew",
                                  builtin: true,
                                  members: [],
                                },
                              ],
                            },
                          }
                        : {
                            stale_timeout: 120,
                            history_cap: 100,
                            replay: false,
                          },
              ),
            put: () => of([]),
            post: () => of({}),
          },
        },
      ],
    }),
  );

  function setup() {
    const fixture = TestBed.createComponent(AppComponent);
    fixture.detectChanges();
    return fixture;
  }

  it("fills the selected directory and keeps the team without submitting", () => {
    const fixture = setup();
    const api = TestBed.inject(RosterConfigService);
    const browse = vi
      .spyOn(api, "browseWorkspace")
      .mockReturnValue(of({ path: "C:\\Projects\\CommuniCore" }));
    const input = fixture.nativeElement.querySelector(
      '.project-add input[type="text"]',
    ) as HTMLInputElement;
    const team = fixture.nativeElement.querySelector(
      '[aria-label="Team for new project"]',
    ) as HTMLSelectElement;
    const add = vi.spyOn(api, "addWorkspace").mockReturnValue(
      of({
        replay: false,
        choices: ["classic"],
        default_roster: "classic",
        projects: [],
      }),
    );
    team.value = "review";
    team.dispatchEvent(new Event("change"));
    fixture.nativeElement.querySelector(".project-browse").click();
    fixture.detectChanges();
    expect(browse).toHaveBeenCalledTimes(1);
    expect(input.value).toBe("C:\\Projects\\CommuniCore");
    expect(team.value).toBe("review");
    expect(add).not.toHaveBeenCalled();
    fixture.destroy();
  });

  it("leaves a manually entered path unchanged when the picker is cancelled", () => {
    const fixture = setup();
    vi.spyOn(
      TestBed.inject(RosterConfigService),
      "browseWorkspace",
    ).mockReturnValue(of({ path: null }));
    const input = fixture.nativeElement.querySelector(
      '.project-add input[type="text"]',
    ) as HTMLInputElement;
    input.value = "D:\\manual\\folder";
    fixture.nativeElement.querySelector(".project-browse").click();
    fixture.detectChanges();
    expect(input.value).toBe("D:\\manual\\folder");
    fixture.destroy();
  });

  it("reports a picker error and keeps manual path entry available", () => {
    const fixture = setup();
    vi.spyOn(
      TestBed.inject(RosterConfigService),
      "browseWorkspace",
    ).mockReturnValue(throwError(() => new Error("picker unavailable")));
    const input = fixture.nativeElement.querySelector(
      '.project-add input[type="text"]',
    ) as HTMLInputElement;
    input.value = "D:\\manual\\folder";
    fixture.nativeElement.querySelector(".project-browse").click();
    fixture.detectChanges();
    expect(
      fixture.nativeElement.querySelector(".project-error").textContent,
    ).toContain("manually");
    expect(input.value).toBe("D:\\manual\\folder");
    expect(input.readOnly).toBe(false);
    expect(fixture.componentInstance.projectBusy()).toBe(false);
    fixture.destroy();
  });

  it("hides the native picker in Demo Mode", () => {
    const fixture = setup();
    fixture.componentInstance.workspacePayload.update((payload) =>
      payload ? { ...payload, replay: true } : payload,
    );
    fixture.detectChanges();
    expect(fixture.nativeElement.querySelector(".project-browse")).toBeNull();
    fixture.destroy();
  });
});
