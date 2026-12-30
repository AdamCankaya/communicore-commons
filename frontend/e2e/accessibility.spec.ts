import { test, expect } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";

test("dashboard landmarks and keyboard-accessible inspector", async ({
  page,
}) => {
  await page.route("**/api/roster", (route) =>
    route.fulfill({
      json: [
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
      ],
    }),
  );
  await page.route("**/api/config", (route) =>
    route.fulfill({
      json: { stale_timeout: 120, history_cap: 100, replay: false },
    }),
  );
  await page.route("**/api/diagnostics", (route) =>
    route.fulfill({ json: { warnings: [] } }),
  );
  await page.route("**/api/agents", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/events", (route) => route.abort());
  await page.route("**/api/roster/active", route => route.fulfill({
    json: { active: "classic", choices: ["classic", "pavilion"] },
  }));
  await page.goto("/");
  await expect(page.getByRole("main")).toBeVisible();
  await expect(
    page.getByRole("navigation", { name: "Project and agent controls" }),
  ).toBeVisible();
  const audit = await new AxeBuilder({ page }).analyze();
  expect(audit.violations).toEqual([]);
  const card = page.getByRole("button", { name: /Inspect Mira/ });
  await card.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("dialog")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Mira" })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(card).toBeFocused();
});

test("expandable project cards preserve focus, expand independently and pass axe", async ({
  page,
}) => {
  const personas = Array.from({ length: 5 }, (_, i) => ({
    id: `classic:${i + 1}`,
    name: `Character ${i + 1}`,
    avatar: `/media/classic:${i + 1}`,
    personality: "Curious",
    background: "A patient guide.",
    role_tags: [],
  }));
  await page.route("**/api/workspaces", (route) =>
    route.fulfill({
      json: {
        replay: false,
        choices: ["classic"],
        default_roster: "classic",
        library: {
          characters: personas,
          teams: [
            {
              id: "classic",
              name: "Classic",
              builtin: true,
              members: personas.map((p) => ({ id: p.id, aliases: [] })),
            },
          ],
        },
        projects: [
          {
            id: "alpha",
            label: "Alpha",
            roster: "classic",
            teams: ["classic"],
            active: 1,
            available: true,
            inherits: false,
            personas,
          },
          {
            id: "beta",
            label: "Beta",
            roster: "",
            teams: [],
            active: 0,
            available: true,
            inherits: false,
            personas,
          },
        ],
      },
    }),
  );
  await page.route("**/api/roster", (route) => route.fulfill({ json: personas }));
  await page.route("**/api/config", (route) =>
    route.fulfill({
      json: { stale_timeout: 120, history_cap: 100, replay: false },
    }),
  );
  await page.route("**/api/diagnostics", (route) =>
    route.fulfill({ json: { warnings: [] } }),
  );
  await page.route("**/api/agents", (route) =>
    route.fulfill({
      json: personas.map((p, i) => ({
        agent_id: p.id,
        runtime_id: `alpha-thread-${i + 1}`,
        workspace: "Alpha",
        status: i === 0 ? "thinking" : "idle",
        current_task: i === 0 ? "Reviewing changes" : "",
        turn_count: i + 1,
        ts: "2026-12-29T12:00:00Z",
      })),
    }),
  );
  await page.route("**/api/events", (route) => route.abort());
  await page.route("**/media/**", (route) =>
    route.fulfill({
      contentType: "image/svg+xml",
      body: '<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64"><circle cx="32" cy="32" r="30" fill="#75e3cb"/></svg>',
    }),
  );

  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/");

  const alphaToggle = page.locator(".project-card-toggle").nth(0);
  const betaToggle = page.locator(".project-card-toggle").nth(1);
  await expect(alphaToggle).toHaveAttribute("aria-expanded", "false");
  await expect(betaToggle).toHaveAttribute("aria-expanded", "false");
  await expect(alphaToggle).toContainText("+1 more");
  await expect(betaToggle).toContainText("No team");
  await expect(betaToggle).toContainText("Idle");

  const collapsedAudit = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21aa"])
    .analyze();
  expect(collapsedAudit.violations).toEqual([]);
  const collapsedCardsAudit = await new AxeBuilder({ page })
    .include(".project-cards")
    .analyze();
  expect(collapsedCardsAudit.violations).toEqual([]);

  await alphaToggle.focus();
  await page.keyboard.press("Enter");
  await expect(alphaToggle).toHaveAttribute("aria-expanded", "true");
  await expect(alphaToggle).toBeFocused();

  await betaToggle.focus();
  await page.keyboard.press("Enter");
  await expect(alphaToggle).toHaveAttribute("aria-expanded", "true");
  await expect(betaToggle).toHaveAttribute("aria-expanded", "true");
  await expect(betaToggle).toBeFocused();

  const expandedAudit = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21aa"])
    .analyze();
  expect(expandedAudit.violations).toEqual([]);
  const expandedCardsAudit = await new AxeBuilder({ page })
    .include(".project-cards")
    .analyze();
  expect(expandedCardsAudit.violations).toEqual([]);

  const agentCard = page.getByRole("button", { name: /Inspect Character 1/ });
  await agentCard.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(agentCard).toBeFocused();

  await page.setViewportSize({ width: 390, height: 844 });
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
});
