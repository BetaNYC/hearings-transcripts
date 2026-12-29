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
// at / (the site root at transcripts.beta.nyc, which 404.html uses), on 127.0.0.1 only.
// Requests to any other host are blocked and listed: the pages must work from the repository alone
// (Google Fonts is the one known outside request; the pages fall back to system fonts without it).
// Each page is checked after the NYSDS components are defined, so the check sees what a reader sees,
// with every <details> opened, so nothing folded away goes unchecked.
//
// Color contrast axe cannot decide (issue #98): axe-core never decides the contrast of text inside an
// SVG chart, a symbol such as an arrow, or a table cell partly scrolled out of view. For each of
// those this script measures the contrast itself (measureContrast): the text's own color against the
// page behind it and every shape drawn under it, keeping the lowest ratio. WCAG AA needs 4.5, or 3
// for large text. A spot below that is a violation (`color-contrast-measured`). A spot that still
// cannot be measured (a gradient, an image, a blend) is listed as undecided for a person. The spots
// are printed grouped by kind, with the count, the pages and the lowest ratio.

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
const SITE_PATH = "/";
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

// Runs in the page. `targets` are the CSS selectors of the elements axe could not decide.
export function measureContrast(targets) {
  const canvas = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
  const parse = (c) => {
    canvas.clearRect(0, 0, 1, 1);
    canvas.fillStyle = "#000";
    canvas.fillStyle = c;
    canvas.fillRect(0, 0, 1, 1);
    const [r, g, b, a] = canvas.getImageData(0, 0, 1, 1).data;
    return [r, g, b, a / 255];
  };
  const over = (top, under) => [0, 1, 2].map((i) => top[i] * top[3] + under[i] * (1 - top[3])).concat(1);
  const lum = ([r, g, b]) => [r, g, b].map((v) => v / 255)
    .map((v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4))
    .reduce((t, v, i) => t + v * [0.2126, 0.7152, 0.0722][i], 0);
  const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((m, n) => n - m); return (x + 0.05) / (y + 0.05); };
  const hex = (c) => "#" + c.slice(0, 3).map((v) => Math.round(v).toString(16).padStart(2, "0")).join("");
  const style = (e) => getComputedStyle(e);
  // Opacity of the element and everything around it, up to (not including) `stop`.
  const opacity = (e, stop) => { let o = 1; for (; e && e !== stop; e = e.parentElement) o *= Number(style(e).opacity); return o; };
  const inSvg = (e) => e.namespaceURI === "http://www.w3.org/2000/svg";
  const behindHtml = (e) => {
    const layers = [];
    for (; e; e = e.parentElement) {
      const st = style(e);
      if (st.backgroundImage !== "none" || st.filter !== "none" || st.mixBlendMode !== "normal") return null;
      const c = parse(st.backgroundColor);
      if (c[3] > 0) layers.push(c);
      if (c[3] === 1) break;
    }
    return layers.reverse().reduce((under, top) => over(top, under), [255, 255, 255, 1]);
  };
  const name = (e) => e.localName + (e.classList[0] ? "." + e.classList[0] : "");
  const where = (e) => {
    const svg = e.closest("svg");
    if (svg) return `chart text in ${name(svg)}`;
    if (e.closest("td, th")) return "table cell partly out of view";
    return `${name(e)} in ${e.parentElement ? name(e.parentElement) : "page"}`;
  };
  return targets.map((sel) => {
    const e = document.querySelector(sel);
    if (!e) return { kind: "element not found", ratio: null, need: 4.5, target: sel, why: "element not found" };
    const out = { kind: where(e), target: sel, text: e.textContent.trim().slice(0, 60), ratio: null };
    const st = style(e);
    const svg = inSvg(e) ? e.closest("svg") : null;
    const root = svg ? svg.ownerSVGElement || svg : null;
    const scale = root && e.getScreenCTM ? Math.abs(e.getScreenCTM().a) : root ? Math.abs(root.getScreenCTM().a) : 1;
    const px = parseFloat(st.fontSize) * scale;
    // WCAG large text: 24 px, or 18.66 px and bold.
    out.need = px >= 24 || (px >= 18.66 && Number(st.fontWeight) >= 700) ? 3 : 4.5;
    const base = behindHtml(root ? root.parentElement : e);
    if (!base || (root && style(root).backgroundImage !== "none")) return { ...out, why: "image, filter or blend behind the text" };
    const page = root ? over(parse(style(root).backgroundColor), base) : base;
    const paint = root ? st.fill : st.color;
    if (/^url|^none|^context/.test(paint)) return { ...out, why: `text painted with ${paint}` };
    const backs = [page];
    if (root) {
      const box = e.getBoundingClientRect();
      for (const shape of root.querySelectorAll("rect, path, circle, ellipse, polygon, polyline, line, image, use, foreignObject")) {
        if (!(shape.compareDocumentPosition(e) & Node.DOCUMENT_POSITION_FOLLOWING)) continue; // drawn after the text
        const b = shape.getBoundingClientRect();
        // One pixel of slack: a label that only touches a bar's edge is not on the bar.
        if (b.right - 1 <= box.left || b.left + 1 >= box.right || b.bottom - 1 <= box.top || b.top + 1 >= box.bottom) continue;
        const s = style(shape);
        if (s.display === "none" || s.visibility === "hidden") continue;
        if (/^(image|use|foreignObject)$/.test(shape.localName) || /^url/.test(s.fill)) return { ...out, why: `${shape.localName} under the text` };
        // A <line> has no inside, so its fill (black unless set) never shows.
        const paints = [[shape.localName === "line" ? "none" : s.fill, s.fillOpacity], [s.stroke, s.strokeOpacity]]
          .filter(([c]) => c !== "none");
        for (const [c, o] of paints) {
          const col = parse(c);
          col[3] *= Number(o) * opacity(shape, root);
          if (col[3] > 0) backs.push(...backs.map((under) => over(col, under)));
        }
        if (backs.length > 512) return { ...out, why: "too many shapes under the text" };
      }
    }
    const fg = parse(paint);
    fg[3] *= (root ? Number(st.fillOpacity) : 1) * opacity(e, null);
    const worst = backs.map((bg) => [ratio(over(fg, bg), bg), bg]).sort((a, b) => a[0] - b[0])[0];
    return { ...out, ratio: Math.round(worst[0] * 100) / 100, fg: hex(over(fg, worst[1])), bg: hex(worst[1]) };
  });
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
        incomplete: Object.fromEntries(r.incomplete.map((v) => [v.id, v.nodes.length])),
        undecided: r.incomplete.filter((v) => v.id === "color-contrast").flatMap((v) => v.nodes.map((n) => n.target.length === 1 ? n.target[0] : "")) };
    }, TAGS);
    result.measured = result.undecided.length ? await page.evaluate(measureContrast, result.undecided) : [];
    delete result.undecided;
    const low = result.measured.filter((m) => m.ratio !== null && m.ratio < m.need);
    if (low.length) {
      result.violations.push({ id: "color-contrast-measured", impact: "serious",
        help: "Text must have enough contrast with what is behind it (measured by a11y_check.mjs)", helpUrl: "",
        nodes: low.map((m) => ({ target: [m.target], html: m.text, summary: `${m.kind}: ${m.fg} on ${m.bg} is ${m.ratio}, needs ${m.need}` })) });
    }
    // Settled spots leave the "needs review" count; only what could not be measured stays.
    const left = result.measured.filter((m) => m.ratio === null).length;
    if (left) result.incomplete["color-contrast"] = left;
    else delete result.incomplete["color-contrast"];
    return result;
  } finally {
    await page.close();
  }
}

function addSpot(spots, page, width, m) {
  const s = (spots[m.kind] ??= { elements: 0, pages: new Set(), pass: 0, fail: 0, undecided: 0, lowest: null });
  s.elements++;
  s.pages.add(page);
  if (m.ratio === null) { s.undecided++; s.example ??= `${page} @${width}px ${m.target}: ${m.why}`; return; }
  if (m.ratio >= m.need) s.pass++; else s.fail++;
  // "Lowest" is the one with the least room above what it needs.
  if (!s.lowest || m.ratio / m.need < s.lowest.ratio / s.lowest.need) {
    s.lowest = { ratio: m.ratio, need: m.need, fg: m.fg, bg: m.bg, text: m.text, page, width };
  }
}

function spotLines(spots) {
  const all = Object.entries(spots).sort((a, b) => b[1].elements - a[1].elements || a[0].localeCompare(b[0]));
  if (!all.length) return ["color contrast axe could not decide: none"];
  const n = all.reduce((t, [, s]) => t + s.elements, 0);
  return [`color contrast axe could not decide: ${n} element(s), ${all.length} kind(s) of spot, measured here:`,
    ...all.map(([kind, s]) => {
      const verdict = s.fail ? `FAIL ${s.fail}` : s.undecided ? `${s.undecided} UNDECIDED (${s.example})` : "pass";
      const low = s.lowest ? `; lowest ${s.lowest.ratio}, needs ${s.lowest.need} (${s.lowest.fg} on ${s.lowest.bg}, "${s.lowest.text}", ${s.lowest.page})` : "";
      return `  ${verdict}: ${kind}: ${s.elements} element(s) on ${s.pages.size} page(s)${low}`;
    })];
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
  const spots = {};
  const jobs = [];
  for (const rel of pages) for (const w of o.widths) jobs.push([rel, w]);
  let next = 0;
  async function worker() {
    while (next < jobs.length) {
      const [rel, w] = jobs[next++];
      let violations, incomplete = {}, measured = [];
      try {
        ({ violations, incomplete, measured } = await checkOne(browser, base, rel, w, blocked));
      } catch (e) {
        violations = [{ id: "check-failed", impact: "critical", help: String(e), nodes: [{ target: [], html: "", summary: "" }] }];
      }
      report.push({ page: rel, width: w, violations, incomplete });
      for (const m of measured) addSpot(spots, rel, w, m);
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
  // "Needs review": what neither axe nor measureContrast could decide. Listed, not failed; a person
  // looks at these.
  const review = {};
  for (const r of report) for (const [id, n] of Object.entries(r.incomplete || {})) review[id] = (review[id] || 0) + n;
  console.log(`\naxe-core ${AXE_VERSION}, rules ${TAGS.join(", ")}; ${pages.length} pages x ${o.widths.length} widths (${o.widths.join(", ")} px)`);
  for (const [id, x] of Object.entries(byRule).sort()) console.log(`  ${id}: ${x.elements} element(s) on ${x.pages.size} page-width(s)`);
  const reviewLine = Object.entries(review).sort().map(([k, v]) => `${k} ${v}`).join(", ");
  for (const line of spotLines(spots)) console.log(line);
  console.log(`needs review (not failed): ${reviewLine || "none"}`);
  console.log(`a11y_check: ${total} violation(s)` + (blocked.size ? `; outside hosts blocked: ${[...blocked].sort().join(", ")}` : ""));
  if (o.json) writeFileSync(o.json, JSON.stringify({ axe: AXE_VERSION, tags: TAGS, widths: o.widths, pages: report, needsReview: review,
    contrastSpots: Object.fromEntries(Object.entries(spots).map(([k, v]) => [k, { ...v, pages: v.pages.size }])),
    byRule: Object.fromEntries(Object.entries(byRule).map(([k, v]) => [k, { elements: v.elements, pageWidths: v.pages.size }])) }, null, 1));
  process.exit(total ? 1 : 0);
}

main().catch((e) => { console.error(e); process.exit(2); });
