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
          read_only: true,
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
    page.getByRole("navigation", { name: "Filter characters" }),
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
