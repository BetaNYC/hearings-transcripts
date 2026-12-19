// Writes the site search index with Pagefind's Node API (issue #73). Called by
// scripts/build_search.py, which makes the records; run that, not this.
//
//   node scripts/pagefind_index.mjs <records.json> <output folder>
//
// records.json is a list of Pagefind custom records ({url, content, language, meta, filters}).
// Pagefind's exact version is pinned in scripts/package.json and package-lock.json.
import { readFile } from "node:fs/promises";
import * as pagefind from "pagefind";

const [src, out] = process.argv.slice(2);
if (!src || !out) {
  console.error("usage: node scripts/pagefind_index.mjs <records.json> <output folder>");
  process.exit(2);
}
const records = JSON.parse(await readFile(src, "utf8"));
const { index, errors } = await pagefind.createIndex({ forceLanguage: "en" });
if (errors.length) throw new Error(errors.join("; "));
for (const r of records) {
  const res = await index.addCustomRecord(r);
  if (res.errors.length) throw new Error(`${r.url}: ${res.errors.join("; ")}`);
}
const w = await index.writeFiles({ outputPath: out });
if (w.errors.length) throw new Error(w.errors.join("; "));
await pagefind.close();
