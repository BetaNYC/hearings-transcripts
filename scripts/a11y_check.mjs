// The accessibility check (issue #76): axe-core against every page a reader sees, at two widths.
//
//   npm ci --prefix scripts            # once per machine: axe-core and puppeteer-core, exact versions
//   node scripts/a11y_check.mjs        # exit 1 on any violation
//
// Options: --widths 1280,360 (default), --json <file> (full report), --page <path> (repeatable;
// default: every page `python3 scripts/check_nysds.py --list` prints), --jobs <n> (default 4),
// --root <folder> (serve and check another copy of the site; the tests use it).
//
// Rules: axe-core's WCAG 2.0 and 2.1 level A and AA rules (tags wcag2a, wcag2aa, wcag21a, wcag21aa).
// Any violation fails the check; there is no allow list.
//
// It drives an installed Chrome or Chromium through puppeteer-core, which downloads no browser:
// set CHROME_PATH, or it tries the usual places (macOS Google Chrome, /usr/bin/google-chrome on
// GitHub's Ubuntu runners, chromium). A small server in this script serves the repository at / and
// at /hearings-transcripts/ (the GitHub Pages path, which 404.html uses), on 127.0.0.1 only.
// Requests to any other host are blocked and listed: the pages must work from the repository alone
// (Google Fonts is the one known outside request; the pages fall back to system fonts without it).
// Each page is checked after the NYSDS components are defined, so the check sees what a reader sees,
// with every <details> opened, so nothing folded away goes unchecked.

import { spawnSync } from "node:child_process";
import { existsSync, readFileSync, statSync, writeFileSync } from "node:fs";
import { createServer } from "node:http";
import { createRequire } from "node:module";
import path from "node:path";
import { fileURLToPath } from "node:url";

const require = createRequire(import.meta.url);
const puppeteer = (await import("puppeteer-core")).default;
const AXE_SOURCE = readFileSync(require.resolve("axe-core/axe.min.js"), "utf8");
const AXE_VERSION = require("axe-core/package.json").version;

const SCRIPTS_REPO = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
let REPO = SCRIPTS_REPO;
const SITE_PATH = "/hearings-transcripts/";
export const TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"];
const TYPES = {
  ".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8",
  ".mjs": "text/javascript; charset=utf-8", ".json": "application/json", ".svg": "image/svg+xml", ".png": "image/png",
  ".jpg": "image/jpeg", ".webp": "image/webp", ".txt": "text/plain; charset=utf-8", ".vtt": "text/vtt; charset=utf-8",
  ".csv": "text/csv; charset=utf-8", ".pdf": "application/pdf", ".wasm": "application/wasm",
  ".pf_meta": "application/octet-stream", ".pf_index": "application/octet-stream", ".pf_fragment": "application/octet-stream",
};

function args(argv) {
  const o = { widths: [1280, 360], json: null, pages: [], jobs: 4, root: null };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === "--widths") o.widths = argv[++i].split(",").map(Number);
    else if (a === "--json") o.json = argv[++i];
    else if (a === "--page") o.pages.push(argv[++i]);
    else if (a === "--jobs") o.jobs = Number(argv[++i]);
    else if (a === "--root") o.root = path.resolve(argv[++i]);
    else throw new Error(`unknown option ${a}`);
  }
  return o;
}

function chromePath() {
  const tries = [process.env.CHROME_PATH, "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/usr/bin/google-chrome", "/usr/bin/google-chrome-stable", "/usr/bin/chromium", "/usr/bin/chromium-browser"];
  const found = tries.find((p) => p && existsSync(p));
  if (!found) throw new Error("no Chrome found: set CHROME_PATH");
  return found;
}

function pageList() {
  const r = spawnSync("python3", [path.join(SCRIPTS_REPO, "scripts/check_nysds.py"), "--list", REPO], { encoding: "utf8" });
  if (r.status !== 0) throw new Error(`check_nysds.py --list failed: ${r.stderr}`);
  return r.stdout.split("\n").filter(Boolean);
}

function serve() {
  const server = createServer((req, res) => {
    let p = decodeURIComponent(new URL(req.url, "http://x").pathname);
    if (p.startsWith(SITE_PATH)) p = "/" + p.slice(SITE_PATH.length);
    let file = path.join(REPO, path.normalize(p));
    if (file !== REPO && !file.startsWith(REPO + path.sep)) { res.writeHead(403).end(); return; }
    if (existsSync(file) && statSync(file).isDirectory()) file = path.join(file, "index.html");
    if (!existsSync(file)) { res.writeHead(404).end("not found"); return; }
    res.writeHead(200, { "content-type": TYPES[path.extname(file)] || "application/octet-stream" });
    res.end(readFileSync(file));
  });
  return new Promise((ok) => server.listen(0, "127.0.0.1", () => ok(server)));
}

async function checkOne(browser, base, rel, width, blocked) {
  const page = await browser.newPage();
  try {
    await page.setViewport({ width, height: 900 });
    await page.setRequestInterception(true);
    page.on("request", (r) => {
      const u = new URL(r.url());
      if (u.protocol === "data:" || u.host === new URL(base).host) r.continue();
      else { blocked.add(u.host); r.abort(); }
    });
    await page.goto(base + rel, { waitUntil: "load", timeout: 60000 });
    // Wait for the NYSDS components on the page to be defined (2 seconds at most), then a frame.
    await page.evaluate(async () => {
      const tags = [...new Set([...document.querySelectorAll("*")].map((e) => e.localName).filter((n) => n.startsWith("nys-")))];
      await Promise.race([Promise.all(tags.map((t) => customElements.whenDefined(t))), new Promise((r) => setTimeout(r, 2000))]);
      // Open every <details>, so the tables and lists folded inside are checked too.
      for (const d of document.querySelectorAll("details")) d.open = true;
      await new Promise((r) => requestAnimationFrame(() => setTimeout(r, 50)));
    });
    await page.evaluate(AXE_SOURCE);
    const result = await page.evaluate(async (tags) => {
      const r = await window.axe.run(document, { runOnly: { type: "tag", values: tags }, resultTypes: ["violations", "incomplete"] });
      return { violations: r.violations.map((v) => ({ id: v.id, impact: v.impact, help: v.help, helpUrl: v.helpUrl,
        nodes: v.nodes.map((n) => ({ target: n.target, html: n.html.slice(0, 300), summary: n.failureSummary })) })),
        incomplete: Object.fromEntries(r.incomplete.map((v) => [v.id, v.nodes.length])) };
    }, TAGS);
    return result;
  } finally {
    await page.close();
  }
}

async function main() {
  const o = args(process.argv.slice(2));
  if (o.root) REPO = o.root;
  const pages = o.pages.length ? o.pages : pageList();
  const server = await serve();
  const base = `http://127.0.0.1:${server.address().port}/`;
  const browser = await puppeteer.launch({ executablePath: chromePath(), headless: true,
    args: ["--no-sandbox", "--disable-gpu", "--font-render-hinting=none"] });
  const blocked = new Set();
  const report = [];
  const jobs = [];
  for (const rel of pages) for (const w of o.widths) jobs.push([rel, w]);
  let next = 0;
  async function worker() {
    while (next < jobs.length) {
      const [rel, w] = jobs[next++];
      let violations, incomplete = {};
      try {
        ({ violations, incomplete } = await checkOne(browser, base, rel, w, blocked));
      } catch (e) {
        violations = [{ id: "check-failed", impact: "critical", help: String(e), nodes: [{ target: [], html: "", summary: "" }] }];
      }
      report.push({ page: rel, width: w, violations, incomplete });
      for (const v of violations) console.log(`${rel} @${w}px: ${v.id} (${v.impact}, ${v.nodes.length} element(s)): ${v.help}`);
    }
  }
  await Promise.all(Array.from({ length: Math.max(1, o.jobs) }, worker));
  await browser.close();
  server.close();
  report.sort((a, b) => a.page.localeCompare(b.page) || a.width - b.width);
  const byRule = {};
  for (const r of report) for (const v of r.violations) {
    byRule[v.id] ??= { elements: 0, pages: new Set() };
    byRule[v.id].elements += v.nodes.length;
    byRule[v.id].pages.add(`${r.page}@${r.width}`);
  }
  const total = Object.values(byRule).reduce((s, x) => s + x.elements, 0);
  // "Needs review": what axe could not decide on its own (for example text over an image). Listed,
  // not failed; a person looks at these.
  const review = {};
  for (const r of report) for (const [id, n] of Object.entries(r.incomplete || {})) review[id] = (review[id] || 0) + n;
  console.log(`\naxe-core ${AXE_VERSION}, rules ${TAGS.join(", ")}; ${pages.length} pages x ${o.widths.length} widths (${o.widths.join(", ")} px)`);
  for (const [id, x] of Object.entries(byRule).sort()) console.log(`  ${id}: ${x.elements} element(s) on ${x.pages.size} page-width(s)`);
  const reviewLine = Object.entries(review).sort().map(([k, v]) => `${k} ${v}`).join(", ");
  console.log(`needs review (not failed): ${reviewLine || "none"}`);
  console.log(`a11y_check: ${total} violation(s)` + (blocked.size ? `; outside hosts blocked: ${[...blocked].sort().join(", ")}` : ""));
  if (o.json) writeFileSync(o.json, JSON.stringify({ axe: AXE_VERSION, tags: TAGS, widths: o.widths, pages: report, needsReview: review,
    byRule: Object.fromEntries(Object.entries(byRule).map(([k, v]) => [k, { elements: v.elements, pageWidths: v.pages.size }])) }, null, 1));
  process.exit(total ? 1 : 0);
}

main().catch((e) => { console.error(e); process.exit(2); });
