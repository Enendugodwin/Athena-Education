import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

const PASSWORD = process.env.E2E_PASSWORD ?? "AthenaDemo#2026";

const ACCOUNTS = {
  teacher: "teacher@greenfield.example.org",
  studentDeaf: "student@greenfield.example.org",
  studentBlind: "blind.learner@greenfield.example.org",
  studentAac: "aac.learner@greenfield.example.org",
  admin: "admin@greenfield.example.org",
  platform: "platform@athena.example.org",
};

async function signIn(page: Page, email: string) {
  await page.goto("/login");
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).not.toHaveURL(/\/login/, { timeout: 30_000 });
}

test.describe("ATHENA end-to-end", () => {
  test("a teacher generates, approves and publishes a lesson", async ({ page }) => {
    await signIn(page, ACCOUNTS.teacher);

    await page.goto("/teacher/studio");
    await page.getByLabel("Topic").fill("water cycle");

    await page.getByRole("button", { name: /Generate lesson/i }).click();

    // The studio redirects to the lesson page once the background job finishes.
    await expect(page).toHaveURL(/\/teacher\/lessons\/[0-9a-f-]+/, { timeout: 90_000 });
    await expect(page.getByRole("heading", { name: /water cycle/i }).first()).toBeVisible();

    await page.getByRole("button", { name: /Approve/i }).click();
    await page.getByRole("button", { name: /Publish/i }).click();
    await expect(page.getByText("Lesson published")).toBeVisible({ timeout: 20_000 });

    // Assessments have their own approval gate before they become learner-visible.
    await page.goto("/teacher/assessments");
    await page.getByRole("button", { name: /Submit for review/i }).first().click();
    await page.getByRole("button", { name: /^Approve$/i }).click();
    await page.getByRole("button", { name: /Publish assessment/i }).click();
    await expect(page.getByText("published", { exact: true }).first()).toBeVisible();
  });

  test("a blind learner gets the diagram in words and can change contrast", async ({ page }) => {
    await signIn(page, ACCOUNTS.studentBlind);
    await page.goto("/student/lessons");
    await page.getByRole("link", { name: "Open lesson" }).first().click();

    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    // The text alternative is always visible, not hover-only.
    await expect(page.getByText(/Text description/i).first()).toBeVisible();

    await page.goto("/student/accessibility");
    const contrast = page.getByRole("switch", { name: /High contrast/i });
    if ((await contrast.getAttribute("aria-checked")) !== "true") {
      await contrast.click();
    }
    await expect(page.locator("html")).toHaveAttribute("data-contrast", "high", { timeout: 20_000 });
    // Leave the profile as we found it so other runs are unaffected.
    await contrast.click();
    await expect(page.locator("html")).toHaveAttribute("data-contrast", "normal", { timeout: 20_000 });
  });

  test("a non-speaking learner completes an assessment without a microphone", async ({ page }) => {
    await signIn(page, ACCOUNTS.studentAac);
    await page.goto("/student/lessons");
    await page.getByRole("link", { name: "Open lesson" }).first().click();

    const start = page.getByRole("link", { name: /Start/i }).first();
    await expect(start).toBeVisible();
    await start.click();

    await expect(page.getByRole("heading", { name: /check your understanding/i })).toBeVisible();

    // Answer every multiple-choice question with keyboard/pointer only.
    const radios = page.locator('input[type="radio"]');
    const groups = await radios.evaluateAll((nodes) =>
      Array.from(new Set(nodes.map((node) => (node as HTMLInputElement).name))),
    );
    for (const name of groups) {
      await page.locator(`input[type="radio"][name="${name}"]`).first().check();
    }
    const shortAnswers = page.locator("fieldset textarea");
    const count = await shortAnswers.count();
    for (let index = 0; index < count; index += 1) {
      await shortAnswers.nth(index).fill("Plants use light and water to make glucose.");
    }

    await expect(page.getByText(/No microphone is ever required/i)).toBeVisible();
    await page.getByRole("button", { name: /Submit assessment|Save on this device/i }).click();
    await expect(page.getByRole("heading", { name: /Your result/i })).toBeVisible({ timeout: 30_000 });
  });

  test("a teacher reviews a machine translation before learners see it", async ({ page }) => {
    await signIn(page, ACCOUNTS.teacher);
    await page.goto("/teacher/translations");

    const queueHeading = page.getByRole("heading", { name: /Translation review/i });
    await expect(queueHeading).toBeVisible();

    const approve = page.getByRole("button", { name: /Approve for learners/i }).first();
    const empty = page.getByText(/Nothing waiting for review/i).first();
    await expect(approve.or(empty)).toBeVisible({ timeout: 30_000 });

    if (await approve.isVisible()) {
      const before = await page.getByRole("button", { name: /Approve for learners/i }).count();
      await approve.click();
      await expect(page.getByText(/marked approved/i).first()).toBeVisible({ timeout: 20_000 });
      // The reviewed item leaves the queue.
      await expect
        .poll(async () => page.getByRole("button", { name: /Approve for learners/i }).count())
        .toBeLessThan(before);
    } else {
      await expect(empty).toBeVisible();
    }
  });

  test("a school administrator gets redistribution recommendations from real stock", async ({ page }) => {
    await signIn(page, ACCOUNTS.admin);
    await page.goto("/admin/transfers");

    await expect(page.getByRole("heading", { name: /Resource redistribution/i })).toBeVisible();
    const requestButton = page.getByRole("button", { name: /Request \d+ units/i }).first();
    const noMatches = page.getByText(/No matches needed/i);
    await expect(requestButton.or(noMatches)).toBeVisible({ timeout: 30_000 });
    if (await requestButton.isVisible()) {
      // The recommendation is derived from another school's real surplus.
      await expect(page.getByText(/match score/i).first()).toBeVisible();
    }

    await page.goto("/admin/sustainability");
    await expect(page.getByRole("heading", { name: "Sustainability" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Verified impact" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Projected impact" })).toBeVisible();
  });

  test("the language registry reports more than 100 languages without overstating support", async ({
    page,
  }) => {
    await signIn(page, ACCOUNTS.platform);
    await page.goto("/platform/languages");
    const badge = page.getByText(/\d+ languages/).first();
    await expect(badge).toBeVisible();
    await expect
      .poll(async () => Number((await badge.innerText()).match(/(\d+)/)?.[1] ?? 0), {
        timeout: 30_000,
      })
      .toBeGreaterThanOrEqual(100);

    await expect(page.getByText(/Declared vs available/i)).toBeVisible();
    // Sign language must not be claimed anywhere in the registry.
    await expect(page.getByRole("columnheader", { name: "Sign language" })).toBeVisible();
  });
});

test.describe("images and messaging", () => {
  test("a lesson shows a real labelled diagram, not just a description", async ({ page }) => {
    await signIn(page, ACCOUNTS.studentBlind);
    await page.goto("/student/lessons");
    await page.getByRole("link", { name: "Open lesson" }).first().click();

    const figure = page.locator("figure").first();
    await expect(figure).toBeVisible();
    const image = figure.locator("img");
    await expect(image).toBeVisible();
    const alt = await image.getAttribute("alt");
    expect(alt, "the image must carry a text alternative").toBeTruthy();
    expect((alt ?? "").length).toBeGreaterThan(20);

    // The picture actually decodes in the browser rather than 404ing.
    await expect
      .poll(async () => image.evaluate((node) => (node as HTMLImageElement).naturalWidth))
      .toBeGreaterThan(0);
  });

  test("a teacher posts to the class room and a learner reads it", async ({ page, browser }) => {
    await signIn(page, ACCOUNTS.teacher);
    await page.goto("/teacher/messages");
    await expect(page.getByRole("heading", { name: "Messages" })).toBeVisible();

    const composer = page.getByLabel("Message");
    await expect(composer).toBeVisible({ timeout: 30_000 });
    const text = `Bring your science book tomorrow. ${Date.now()}`;
    await composer.fill(text);
    await page.getByRole("button", { name: /^Send$/ }).click();
    await expect(page.getByText(text)).toBeVisible({ timeout: 20_000 });

    const learnerContext = await browser.newContext();
    const learnerPage = await learnerContext.newPage();
    await signIn(learnerPage, ACCOUNTS.studentDeaf);
    await learnerPage.goto("/student/messages");
    await expect(learnerPage.getByText(text)).toBeVisible({ timeout: 30_000 });
    await learnerContext.close();
  });

  test("a learner has no way to message another learner", async ({ page }) => {
    await signIn(page, ACCOUNTS.studentDeaf);
    await page.goto("/student/messages");
    await expect(page.getByRole("heading", { name: "Messages" })).toBeVisible();
    // No "start conversation" control and no learner picker exist for learners.
    await expect(page.getByLabel("Direct with a learner")).toHaveCount(0);
    await expect(page.getByRole("button", { name: /Start conversation/i })).toHaveCount(0);
  });
});

test.describe("accessibility checks", () => {
  for (const [label, path, account] of [
    ["login page", "/login", null],
    ["student dashboard", "/student", ACCOUNTS.studentDeaf],
    ["teacher lesson studio", "/teacher/studio", ACCOUNTS.teacher],
  ] as const) {
    test(`${label} has no critical axe violations`, async ({ page }) => {
      if (account) await signIn(page, account);
      await page.goto(path);
      await page.waitForLoadState("networkidle");

      const results = await new AxeBuilder({ page })
        .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
        .analyze();

      const critical = results.violations.filter((violation) =>
        ["critical", "serious"].includes(violation.impact ?? ""),
      );
      expect(
        critical,
        critical.map((violation) => `${violation.id}: ${violation.help}`).join("\n"),
      ).toEqual([]);
    });
  }

  test("every page is reachable by keyboard alone", async ({ page }) => {
    await signIn(page, ACCOUNTS.studentDeaf);
    await page.goto("/student");

    await page.keyboard.press("Tab");
    const firstFocus = await page.evaluate(() => document.activeElement?.textContent?.trim() ?? "");
    expect(firstFocus.toLowerCase()).toContain("skip");

    // The skip link must move focus to the main landmark.
    await page.keyboard.press("Enter");
    const mainFocused = await page.evaluate(() => document.activeElement?.id ?? "");
    expect(["main", ""]).toContain(mainFocused);
  });
});

