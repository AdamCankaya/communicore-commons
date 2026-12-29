import { TestBed } from "@angular/core/testing";
import { By } from "@angular/platform-browser";
import { CharacterLibraryComponent } from "./character-library";
import { AnimatedAvatarComponent } from "./animated-avatar";
import { LibraryPayload } from "./models";

describe("CharacterLibraryComponent", () => {
  const library: LibraryPayload = {
    characters: [
      {
        id: "basil-01",
        name: "Atlas",
        avatar: "/atlas.svg",
        personality: "Steady",
        background: "BASIL lead",
        role_tags: ["coordination"],
        theme: "BASIL",
      },
      {
        id: "pavilion-03",
        name: "Sprout",
        avatar: "/sprout.svg",
        personality: "Observant",
        background: "Pavilion character",
        role_tags: ["analysis"],
        theme: "Pavilion Crew",
      },
    ],
    teams: [
      {
        id: "basil",
        name: "BASIL",
        builtin: true,
        members: [{ id: "basil-01", aliases: ["BASIL Atlas"] }],
      },
    ],
  };

  beforeEach(() => {
    TestBed.configureTestingModule({ imports: [CharacterLibraryComponent] });
  });

  it("filters the character grid by theme and search", () => {
    const fixture = TestBed.createComponent(CharacterLibraryComponent);
    fixture.componentRef.setInput("library", library);
    fixture.componentRef.setInput("projects", []);
    fixture.componentRef.setInput("agents", []);
    fixture.detectChanges();
    expect(
      fixture.nativeElement.querySelectorAll(".character-card").length,
    ).toBe(2);
    const theme = fixture.nativeElement.querySelector(
      "#character-theme",
    ) as HTMLSelectElement;
    theme.value = "BASIL";
    theme.dispatchEvent(new Event("change"));
    fixture.detectChanges();
    expect(
      fixture.nativeElement.querySelectorAll(".character-card").length,
    ).toBe(1);
    expect(
      fixture.nativeElement.querySelector(".character-card").textContent,
    ).toContain("Atlas");
  });

  it("previews preset and states locally, resets to Classic, and cancels without saving", () => {
    const fixture = TestBed.createComponent(CharacterLibraryComponent);
    fixture.componentRef.setInput("library", library);
    fixture.componentRef.setInput("projects", []);
    fixture.componentRef.setInput("agents", [
      { agent_id: "basil-01", status: "idle" } as never,
    ]);
    const saved: unknown[] = [];
    fixture.componentInstance.save.subscribe((value) => saved.push(value));
    fixture.detectChanges();
    fixture.componentInstance.newCharacter();
    fixture.detectChanges();
    const preset = fixture.nativeElement.querySelector(
      '[aria-label="Animation preset"]',
    ) as HTMLSelectElement;
    preset.value = "botanical";
    preset.dispatchEvent(new Event("change"));
    fixture.detectChanges();
    expect(
      fixture.nativeElement.querySelector(".animation-description").textContent,
    ).toContain("Organic");
    expect(
      fixture.debugElement
        .query(By.directive(AnimatedAvatarComponent))
        .componentInstance.preset(),
    ).toBe("botanical");
    const stale = Array.from(
      fixture.nativeElement.querySelectorAll(
        ".preview-controls button",
      ) as NodeListOf<HTMLButtonElement>,
    ).find((button) => button.textContent?.includes("Stale"))!;
    stale.click();
    expect(fixture.componentInstance.previewStatus()).toBe("stale");
    expect(fixture.componentInstance.agents()[0].status).toBe("idle");
    fixture.nativeElement
      .querySelector(".animation-heading .text-button")
      .click();
    fixture.detectChanges();
    expect(preset.value).toBe("classic");
    fixture.nativeElement.querySelector(".form-title .text-button").click();
    expect(saved).toHaveLength(0);
  });

  it("saves the selected preset with the character", () => {
    const fixture = TestBed.createComponent(CharacterLibraryComponent);
    fixture.componentRef.setInput("library", library);
    fixture.componentRef.setInput("projects", []);
    fixture.componentRef.setInput("agents", []);
    const saved: Record<string, unknown>[] = [];
    fixture.componentInstance.save.subscribe((value) => saved.push(value));
    fixture.detectChanges();
    fixture.componentInstance.newCharacter();
    fixture.detectChanges();
    const form = fixture.nativeElement.querySelector(
      ".edit-form",
    ) as HTMLFormElement;
    const name = form.querySelector("input") as HTMLInputElement;
    name.value = "Fern";
    name.dispatchEvent(new Event("input"));
    const preset = form.querySelector(
      '[aria-label="Animation preset"]',
    ) as HTMLSelectElement;
    preset.value = "cosmic";
    preset.dispatchEvent(new Event("change"));
    form.dispatchEvent(new Event("submit"));
    expect(saved[0]).toMatchObject({
      name: "Fern",
      animation: { preset: "cosmic" },
    });
  });

  it("creates custom characters with their theme and specialties", () => {
    const fixture = TestBed.createComponent(CharacterLibraryComponent);
    fixture.componentRef.setInput("library", library);
    fixture.componentRef.setInput("projects", []);
    fixture.componentRef.setInput("agents", []);
    const saved: Record<string, unknown>[] = [];
    fixture.componentInstance.save.subscribe((value) => saved.push(value));
    fixture.detectChanges();
    fixture.nativeElement.querySelector(".gold-button").click();
    fixture.detectChanges();
    const form = fixture.nativeElement.querySelector(
      ".edit-form",
    ) as HTMLFormElement;
    const inputs = form.querySelectorAll("input");
    (inputs[0] as HTMLInputElement).value = "Reef";
    inputs[0].dispatchEvent(new Event("input"));
    (inputs[1] as HTMLInputElement).value = "Deep Sea";
    inputs[1].dispatchEvent(new Event("input"));
    (inputs[2] as HTMLInputElement).value = "security, research";
    inputs[2].dispatchEvent(new Event("input"));
    form.dispatchEvent(new Event("submit"));
    expect(saved[0]).toMatchObject({
      action: "character",
      name: "Reef",
      theme: "Deep Sea",
      role_tags: ["security", "research"],
    });
  });

  it("shows built-in teams as read-only and offers duplication", () => {
    const fixture = TestBed.createComponent(CharacterLibraryComponent);
    fixture.componentRef.setInput("library", library);
    fixture.componentRef.setInput("projects", [
      {
        id: "p",
        label: "BASIL project",
        roster: "",
        active: 0,
        available: true,
        inherits: true,
        personas: [],
        teams: ["basil"],
      },
    ]);
    fixture.componentRef.setInput("agents", []);
    fixture.detectChanges();
    fixture.nativeElement.querySelectorAll(".library-tabs button")[1].click();
    fixture.detectChanges();
    expect(fixture.nativeElement.textContent).toContain("BASIL");
    expect(fixture.nativeElement.textContent).toContain("1 projects");
    fixture.nativeElement.querySelector(".team-summary").click();
    fixture.detectChanges();
    expect(
      fixture.nativeElement.querySelector(
        '[aria-label="Matching aliases for Atlas"]',
      ),
    ).toBeNull();
    expect(
      fixture.nativeElement.querySelector(".team-picker button"),
    ).toBeNull();
    expect(fixture.nativeElement.textContent).toContain(
      "Duplicate to customize",
    );
  });

  it("creates a team from portrait tiles and preserves all chosen members and aliases in the save event", () => {
    const fixture = TestBed.createComponent(CharacterLibraryComponent);
    fixture.componentRef.setInput("library", library);
    fixture.componentRef.setInput("projects", []);
    fixture.componentRef.setInput("agents", []);
    const saved: Record<string, unknown>[] = [];
    fixture.componentInstance.save.subscribe((value) => saved.push(value));
    fixture.detectChanges();
    fixture.nativeElement.querySelectorAll(".library-tabs button")[1].click();
    fixture.detectChanges();
    fixture.nativeElement.querySelector(".teams-toolbar .gold-button").click();
    fixture.detectChanges();
    const form = fixture.nativeElement.querySelector(
      ".team-new-form",
    ) as HTMLFormElement;
    const name = form.querySelector("input") as HTMLInputElement;
    name.value = "My crew";
    name.dispatchEvent(new Event("input"));
    const picks = form.querySelectorAll(
      ".team-pick",
    ) as NodeListOf<HTMLButtonElement>;
    picks[0].click();
    picks[1].click();
    fixture.detectChanges();
    const aliasInputs = form.querySelectorAll(
      ".team-new-form label input",
    ) as NodeListOf<HTMLInputElement>;
    expect(aliasInputs.length).toBe(3);
    aliasInputs[1].value = "Atlas build agent";
    aliasInputs[1].dispatchEvent(new Event("input"));
    form.dispatchEvent(new Event("submit"));
    expect(saved[0]).toMatchObject({
      action: "team",
      name: "My crew",
      members: [
        { id: "basil-01", aliases: ["Atlas build agent"] },
        { id: "pavilion-03", aliases: [] },
      ],
    });
    expect(fixture.componentInstance.editingTeam()?.members.length).toBe(2);
    fixture.componentInstance.completeSave();
    expect(fixture.componentInstance.editingTeam()).toBeNull();
  });
});
