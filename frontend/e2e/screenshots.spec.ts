import { expect, test, type Page } from "@playwright/test";

/**
 * Captures the product tour used in the README and documentation.
 *
 *   npx playwright test screenshots --project=chromium
 *
 * Each surface is captured from the seeded demonstration school, so the images
 * show real API data rather than mocked content.
 */

const PASSWORD = process.env.E2E_PASSWORD ?? "AthenaDemo#2026";
const OUT = "../docs/screenshots";

const ACCOUNTS = {
  teacher: "teacher@greenfield.example.org",
  student: "student@greenfield.example.org",
  blind: "blind.learner@greenfield.example.org",
  aac: "aac.learner@greenfield.example.org",
  admin: "admin@greenfield.example.org",
  platform: "platform@athena.example.org",
};

test.use({ viewport: { width: 1440, height: 950 }, deviceScaleFactor: 1 });

async function signIn(page: Page, email: string) {
  await page.goto("/login");
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).not.toHaveURL(/\/login/, { timeout: 30_000 });
  await page.waitForLoadState("networkidle");
}

async function shoot(page: Page, name: string, fullPage = false) {
  await page.waitForTimeout(500);
  await page.screenshot({ path: `${OUT}/${name}.png`, fullPage });
  console.log(`captured ${name}.png`);
}

test.describe.configure({ mode: "serial" });

test("capture the product tour", async ({ page, browser }) => {
  test.setTimeout(240_000);

  await page.goto("/login");
  await page.waitForLoadState("networkidle");
  await shoot(page, "01-sign-in");

  // ---------------------------------------------------------------- teacher
  await signIn(page, ACCOUNTS.teacher);
  await shoot(page, "02-teacher-dashboard");

  await page.goto("/teacher/studio");
  await page.getByLabel("Topic").fill("The digestive system");
  await shoot(page, "03-lesson-studio");

  await page.goto("/teacher/lessons");
  await page.getByRole("link", { name: /digestive|photosynthesis/i }).first().click();
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await shoot(page, "04-lesson-editor");

  await page.getByRole("tab", { name: /Translations/i }).click();
  await shoot(page, "05-translations");

  await page.goto("/teacher/translations");
  await page.waitForLoadState("networkidle");
  await shoot(page, "06-translation-review", true);

  await page.goto("/teacher/messages");
  await page.waitForLoadState("networkidle");
  await page.waitForTimeout(1500);
  await shoot(page, "07-teacher-messages");

  // ---------------------------------------------------------------- learner
  const blind = await browser.newContext({ viewport: { width: 1440, height: 950 } });
  const blindPage = await blind.newPage();
  await signIn(blindPage, ACCOUNTS.blind);
  await shoot(blindPage, "08-student-dashboard");

  await blindPage.goto("/student/lessons");
  await blindPage.getByRole("link", { name: "Open lesson" }).first().click();
  const figure = blindPage.locator("figure").first();
  await expect(figure).toBeVisible();
  await figure.scrollIntoViewIfNeeded();
  await shoot(blindPage, "09-lesson-with-diagram");
  await blind.close();

  // Assessment + tutor as the non-speaking learner.
  const aac = await browser.newContext({ viewport: { width: 1440, height: 950 } });
  const aacPage = await aac.newPage();
  await signIn(aacPage, ACCOUNTS.aac);

  await aacPage.goto("/student/lessons");
  await aacPage.getByRole("link", { name: "Open lesson" }).first().click();
  await expect(aacPage.getByRole("heading", { level: 1 })).toBeVisible({ timeout: 30_000 });
  const start = aacPage.getByRole("link", { name: /Start/i }).first();
  await expect(start).toBeVisible({ timeout: 30_000 });
  if (true) {
    await start.click();
    const radios = aacPage.locator('input[type="radio"]');
    const groups = await radios.evaluateAll((nodes) =>
      Array.from(new Set(nodes.map((node) => (node as HTMLInputElement).name))),
    );
    for (const name of groups) {
      await aacPage.locator(`input[type="radio"][name="${name}"]`).first().check();
    }
    await shoot(aacPage, "10-assessment-aac");
    const shortAnswers = aacPage.locator("fieldset textarea");
    const shortCount = await shortAnswers.count();
    for (let index = 0; index < shortCount; index += 1) {
      await shortAnswers.nth(index).fill("Plants use light and water to make glucose.");
    }
    await aacPage.getByRole("button", { name: /Submit assessment|Save on this device/i }).click();
    await expect(aacPage.getByRole("heading", { name: /Your result/i })).toBeVisible({ timeout: 30_000 });
    await shoot(aacPage, "11-assessment-result");
  }

  await aacPage.goto("/student/tutor");
  await aacPage.getByLabel("Your question").fill("Why do plants release oxygen?");
  await aacPage.getByRole("button", { name: /Ask/i }).click();
  await expect(aacPage.getByText(/confidence:/i).first()).toBeVisible({ timeout: 60_000 });
  await shoot(aacPage, "12-ai-tutor");

  await aacPage.goto("/student/accessibility");
  await aacPage.waitForLoadState("networkidle");
  await shoot(aacPage, "13-accessibility-settings", true);
  await aac.close();

  const deaf = await browser.newContext({ viewport: { width: 1440, height: 950 } });
  const deafPage = await deaf.newPage();
  await signIn(deafPage, ACCOUNTS.student);
  await deafPage.goto("/student/messages");
  await deafPage.waitForLoadState("networkidle");
  await deafPage.waitForTimeout(1500);
  await shoot(deafPage, "14-student-messages");
  await deaf.close();

  // ------------------------------------------------------------------ admin
  const admin = await browser.newContext({ viewport: { width: 1440, height: 950 } });
  const adminPage = await admin.newPage();
  await signIn(adminPage, ACCOUNTS.admin);
  await shoot(adminPage, "15-school-overview");

  await adminPage.goto("/admin/inventory");
  await adminPage.waitForLoadState("networkidle");
  await shoot(adminPage, "16-inventory", true);

  await adminPage.goto("/admin/transfers");
  await adminPage.waitForLoadState("networkidle");
  await shoot(adminPage, "17-redistribution-recommendations", true);

  await adminPage.goto("/admin/sustainability");
  await adminPage.waitForLoadState("networkidle");
  await shoot(adminPage, "18-sustainability", true);
  await admin.close();

  // --------------------------------------------------------------- platform
  const platform = await browser.newContext({ viewport: { width: 1440, height: 950 } });
  const platformPage = await platform.newPage();
  await signIn(platformPage, ACCOUNTS.platform);
  await shoot(platformPage, "19-platform-overview");

  await platformPage.goto("/platform/languages");
  await platformPage.waitForLoadState("networkidle");
  await shoot(platformPage, "20-language-registry", true);

  await platformPage.goto("/platform/providers");
  await platformPage.waitForLoadState("networkidle");
  await shoot(platformPage, "21-ai-providers");

  await platformPage.goto("/platform/jobs");
  await platformPage.waitForLoadState("networkidle");
  await shoot(platformPage, "22-jobs-and-costs", true);
  await platform.close();
});
