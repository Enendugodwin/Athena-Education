const { chromium } = require("@playwright/test");
const path = require("path");

const BASE = process.env.SHOT_BASE ?? "http://127.0.0.1:3000";
const OUT = path.resolve(__dirname, "..", "..", "docs", "screenshots");
const PASSWORD = "AthenaDemo#2026";

const ACCOUNTS = {
  teacher: "teacher@greenfield.example.org",
  admin: "admin@greenfield.example.org",
  student: "student@greenfield.example.org",
  platform: "platform@athena.example.org",
};

async function shot(page, name) {
  await page.addStyleTag({ content: "nextjs-portal{display:none!important}" }).catch(() => {});
  await page.waitForTimeout(800);
  await page.screenshot({ path: path.join(OUT, name), fullPage: false });
  console.log("captured", name);
}

async function open(page, route) {
  await page.goto(`${BASE}${route}`, { waitUntil: "domcontentloaded" });
  await page.waitForLoadState("networkidle");
}

async function rolePage(browser, email) {
  const context = await browser.newContext({
    viewport: { width: 1440, height: 900 },
    deviceScaleFactor: 1,
  });
  const page = await context.newPage();
  await page.goto(`${BASE}/login`, { waitUntil: "domcontentloaded" });
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.waitForURL((url) => !url.pathname.endsWith("/login"), { timeout: 45000 });
  await page.waitForLoadState("networkidle");
  return { context, page };
}

(async () => {
  const browser = await chromium.launch({ headless: true });

  // Public sign-in
  {
    const context = await browser.newContext({
      viewport: { width: 1440, height: 900 },
      deviceScaleFactor: 1,
    });
    const page = await context.newPage();
    await page.goto(`${BASE}/login`, { waitUntil: "domcontentloaded" });
    await shot(page, "01-sign-in.png");
    await context.close();
  }

  // Teacher
  {
    const { context, page } = await rolePage(browser, ACCOUNTS.teacher);
    await shot(page, "02-teacher-dashboard.png");
    await open(page, "/teacher/studio");
    await shot(page, "03-lesson-studio.png");

    const lessons = await page.evaluate(async () => {
      const token = window.localStorage.getItem("athena.access");
      const res = await fetch("/backend/api/v1/lessons", {
        headers: { Authorization: `Bearer ${token}` },
      });
      return res.ok ? await res.json() : [];
    });
    if (lessons?.[0]?.id) {
      await open(page, `/teacher/lessons/${lessons[0].id}`);
      await shot(page, "04-lesson-editor.png");
    }
    await open(page, "/teacher/assessments");
    await shot(page, "05-assessment-review.png");
    await open(page, "/teacher/attendance");
    await shot(page, "06-attendance.png");
    await open(page, "/teacher/performance");
    await shot(page, "07-performance.png");
    await open(page, "/teacher/translations");
    await shot(page, "08-translations.png");
    await open(page, "/teacher/classes");
    await shot(page, "09-classes.png");
    await open(page, "/teacher/students");
    await shot(page, "10-learners.png");
    await context.close();
  }

  // Learner
  {
    const { context, page } = await rolePage(browser, ACCOUNTS.student);
    await shot(page, "11-student-dashboard.png");
    await open(page, "/student/lessons");
    const openLesson = page.getByRole("link", { name: /open lesson/i }).first();
    if (await openLesson.count()) {
      await openLesson.click();
      await page.waitForLoadState("networkidle");
      await shot(page, "12-lesson-reader.png");
      const start = page.getByRole("link", { name: /start/i }).first();
      if (await start.count()) {
        await start.click();
        await page.waitForLoadState("networkidle");
        await shot(page, "13-assessment.png");
      }
    }
    await open(page, "/student/accessibility");
    await shot(page, "14-accessibility.png");
    await open(page, "/student/tutor");
    await shot(page, "15-ai-tutor.png");
    await context.close();
  }

  // School administrator
  {
    const { context, page } = await rolePage(browser, ACCOUNTS.admin);
    await shot(page, "16-school-overview.png");
    await open(page, "/admin/inventory");
    await shot(page, "17-inventory.png");
    await open(page, "/admin/transfers");
    await shot(page, "18-redistribution.png");
    await open(page, "/admin/sustainability");
    await shot(page, "19-sustainability.png");
    await open(page, "/education");
    await shot(page, "20-education-intelligence.png");
    await context.close();
  }

  // Platform administrator
  {
    const { context, page } = await rolePage(browser, ACCOUNTS.platform);
    await shot(page, "21-platform-overview.png");
    await open(page, "/platform/languages");
    await shot(page, "22-language-registry.png");
    await open(page, "/platform/providers");
    await shot(page, "23-ai-providers.png");
    await open(page, "/platform/audit");
    await shot(page, "24-audit-log.png");
    await context.close();
  }

  await browser.close();
  console.log("done");
})().catch((error) => {
  console.error(error.message);
  process.exit(1);
});
