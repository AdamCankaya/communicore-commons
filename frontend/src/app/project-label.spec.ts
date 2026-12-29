import { describe, expect, it } from "vitest";
import { projectDisplayName } from "./project-label";

describe("projectDisplayName", () => {
  it("hides the path identifier for a uniquely named project", () => {
    expect(projectDisplayName("communicore · 0123456789abcdef", [
      { label: "communicore · 0123456789abcdef" },
    ])).toBe("communicore");
  });

  it("keeps identifiers when projects share a folder name", () => {
    const projects = [
      { label: "communicore · 0123456789abcdef" },
      { label: "CommuniCore · fedcba9876543210" },
    ];
    expect(projectDisplayName(projects[0].label, projects)).toBe(projects[0].label);
    expect(projectDisplayName(projects[1].label, projects)).toBe(projects[1].label);
  });

  it("leaves labels without the exact generated suffix unchanged", () => {
    const projects = [{ label: "communicore · short" }];
    expect(projectDisplayName("communicore · short", projects)).toBe("communicore · short");
    expect(projectDisplayName("communicore · 0123456789abcdeg", projects))
      .toBe("communicore · 0123456789abcdeg");
  });

  it("does not treat duplicate copies of one full label as name collisions", () => {
    const projects = [
      { label: "communicore · 0123456789abcdef" },
      { label: "communicore · 0123456789abcdef" },
    ];
    expect(projectDisplayName(projects[0].label, projects)).toBe("communicore");
  });
});
