const HASHED_PROJECT_LABEL = /^(.*) · ([0-9a-fA-F]{16})$/;

function folderName(label: string): string {
  return label.match(HASHED_PROJECT_LABEL)?.[1] ?? label;
}

/** Hide path-derived suffixes unless they distinguish projects with the same name. */
export function projectDisplayName(
  label: string,
  projects: readonly { label: string }[],
): string {
  const match = label.match(HASHED_PROJECT_LABEL);
  if (!match) return label;
  const name = match[1].toLocaleLowerCase();
  const distinctNames = new Set(
    projects
      .filter(project => folderName(project.label).toLocaleLowerCase() === name)
      .map(project => project.label),
  );
  return distinctNames.size > 1 ? label : match[1];
}
