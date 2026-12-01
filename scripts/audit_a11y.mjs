/**
 * Accessibility audit: runs axe-core against each page in a real browser.
 *
 * This is the check that caught the two violations the hand-written tests
 * in tests/test_frontend.py could not see -- a dropzone whose aria-label
 * hid its own visible text, and an unlabelled table header. Those are now
 * pinned by pytest; this script is what finds the next ones.
 *
 * It is deliberately not part of the pytest suite: it needs Node and a
 * Chrome binary, which CI for a Python project should not have to carry.
 *
 *   npm install axe-core puppeteer-core
 *   python backend/app.py &
 *   node scripts/audit_a11y.mjs
 *
 * Exits non-zero if any page has a violation, so it can gate a release.
 */
import fs from "node:fs";
import process from "node:process";
import puppeteer from "puppeteer-core";

const BASE = process.env.BASE_URL || "http://127.0.0.1:5000";
const PAGES = ["index.html", "scan.html", "analytics.html"];

const CHROME_CANDIDATES = [
  process.env.CHROME_PATH,
  "/usr/bin/google-chrome",
  "/usr/bin/chromium",
  "/usr/bin/chromium-browser",
  "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
  "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
].filter(Boolean);

const executablePath = CHROME_CANDIDATES.find((p) => fs.existsSync(p));
if (!executablePath) {
  console.error("No Chrome found. Set CHROME_PATH to your browser binary.");
  process.exit(2);
}

const axeSource = fs.readFileSync(
  new URL("../node_modules/axe-core/axe.min.js", import.meta.url),
  "utf8",
);

const browser = await puppeteer.launch({
  executablePath,
  args: ["--no-sandbox", "--disable-gpu"],
});

let totalViolations = 0;

for (const name of PAGES) {
  const page = await browser.newPage();
  await page.setViewport({ width: 1280, height: 900 });

  try {
    await page.goto(`${BASE}/${name}`, { waitUntil: "networkidle0", timeout: 15000 });
  } catch {
    console.error(`\n=== ${name} ===\n  could not load -- is the backend running on ${BASE}?`);
    totalViolations += 1;
    await page.close();
    continue;
  }

  // The dashboard renders after its fetch resolves; give it a beat so the
  // audit sees the real charts and table rather than the skeleton.
  await new Promise((r) => setTimeout(r, 800));

  await page.evaluate(axeSource);
  const { violations } = await page.evaluate(
    async () => await window.axe.run(document, { resultTypes: ["violations"] }),
  );

  console.log(`\n=== ${name} ===`);
  if (violations.length === 0) {
    console.log("  no violations");
  } else {
    totalViolations += violations.length;
    for (const v of violations) {
      console.log(`  [${v.impact}] ${v.id}: ${v.help}`);
      console.log(`      ${v.helpUrl}`);
      for (const node of v.nodes.slice(0, 4)) {
        console.log(`      at ${node.target.join(" ")}`);
      }
    }
  }
  await page.close();
}

await browser.close();

console.log(
  totalViolations === 0
    ? "\nAll pages clean."
    : `\n${totalViolations} violation group(s) across ${PAGES.length} pages.`,
);
process.exit(totalViolations === 0 ? 0 : 1);
