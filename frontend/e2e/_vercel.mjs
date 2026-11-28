import { chromium } from "@playwright/test";

const BASE = process.env.VERCEL_URL || "https://athena-education.vercel.app";
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1440, height: 950 } });

const problems = [];
page.on("pageerror", (e) => problems.push(`PAGEERROR ${e.message}`));
page.on("console", (m) => m.type() === "error" && problems.push(`CONSOLE ${m.text().slice(0, 160)}`));
page.on("response", (r) => {
  if (r.status() >= 400 && !r.url().includes("favicon")) {
    problems.push(`HTTP ${r.status()} ${r.url().slice(0, 120)}`);
  }
});

const started = Date.now();
await page.goto(BASE, { waitUntil: "domcontentloaded", timeout: 60000 });
console.log("loaded:", BASE, `in ${Math.round((Date.now() - started) / 1000)}s`);
console.log("title:", await page.title());

await page.getByLabel("Email address").fill("teacher@greenfield.example.org");
await page.getByLabel("Password").fill("AthenaDemo#2026");
await page.getByRole("button", { name: "Sign in" }).click();
await page.waitForURL(/\/teacher/, { timeout: 60000 });
console.log("signed in, dashboard heading:", (await page.getByRole("heading", { level: 1 }).first().innerText()).trim());

await page.goto(`${BASE}/teacher/lessons`, { waitUntil: "networkidle", timeout: 60000 });
const lessonLinks = await page.getByRole("link", { name: /Photosynthesis|Water Cycle|Gravity/i }).count();
console.log("lessons listed:", lessonLinks);

await page.getByRole("link", { name: /Photosynthesis|Water Cycle|Gravity/i }).first().click();
await page.getByRole("heading", { level: 1 }).waitFor({ timeout: 60000 });
console.log("lesson opened:", (await page.getByRole("heading", { level: 1 }).innerText()).trim());

await page.getByRole("tab", { name: /Accessibility assets/i }).click();
await page.waitForTimeout(2500);
const images = page.locator("main img");
const count = await images.count();
let decoded = 0;
if (count > 0) {
  decoded = await images.first().evaluate((n) => n.naturalWidth);
}
console.log(`asset images: ${count}, first natural width: ${decoded}`);

await page.screenshot({ path: "../docs/screenshots/23-vercel-deployment.png" });
console.log("problems:", problems.length ? problems.slice(0, 6).join(" | ") : "none");
await browser.close();
