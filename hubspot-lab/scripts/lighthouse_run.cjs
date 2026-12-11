// Runs Lighthouse (CLI, headless Edge or Chrome) on a list of page URLs and writes one compact JSON of the scores and
// the lab metrics, so the numbers in the README come from a saved run and not from memory.
//
//   node hubspot-lab/scripts/lighthouse_run.cjs <out.json> <mobile|desktop> <url> [<url> ...]
//
// Needs Node 18+ and network access to fetch the lighthouse package on first use (npx). Set CHROME_PATH to the browser
// binary if it is not found. The category scores are 0 to 100. The metrics are the lab values from one run on this
// machine and connection, so they move a little from run to run; the saved file records the Lighthouse version too.
"use strict";
const { spawnSync } = require("child_process");
const fs = require("fs");
const os = require("os");
const path = require("path");

const METRICS = {
  "first-contentful-paint": "fcp_ms",
  "largest-contentful-paint": "lcp_ms",
  "total-blocking-time": "tbt_ms",
  "cumulative-layout-shift": "cls",
  "speed-index": "speed_index_ms",
  "interactive": "tti_ms",
  "total-byte-weight": "page_bytes",
};

function summarise(lhr) {
  const scores = {};
  for (const [id, cat] of Object.entries(lhr.categories)) scores[id] = Math.round((cat.score || 0) * 100);
  const metrics = {};
  for (const [audit, name] of Object.entries(METRICS)) {
    const a = lhr.audits[audit];
    if (a && typeof a.numericValue === "number") metrics[name] = audit === "cumulative-layout-shift" ? Number(a.numericValue.toFixed(3)) : Math.round(a.numericValue);
  }
  const failed = Object.values(lhr.audits)
    .filter((a) => a.score !== null && a.score < 0.9 && a.scoreDisplayMode === "binary")
    .map((a) => a.id);
  return { url: lhr.finalDisplayedUrl || lhr.finalUrl, scores, metrics, failed_audits: failed };
}

function runOne(url, preset) {
  const tmp = path.join(os.tmpdir(), "lh-" + Date.now() + "-" + Math.random().toString(16).slice(2) + ".json");
  const args = ["--yes", "lighthouse", url, "--output=json", "--output-path=" + tmp, "--quiet",
    "--chrome-flags=--headless=new --no-sandbox", "--only-categories=performance,accessibility,best-practices,seo"];
  if (preset === "desktop") args.push("--preset=desktop");
  const r = spawnSync(process.platform === "win32" ? "npx.cmd" : "npx", args, { encoding: "utf8", shell: process.platform === "win32" });
  if (r.status !== 0 || !fs.existsSync(tmp)) throw new Error("lighthouse failed for " + url + ": " + (r.stderr || r.stdout || "").slice(-400));
  const lhr = JSON.parse(fs.readFileSync(tmp, "utf8"));
  fs.unlinkSync(tmp);
  return { lhr, summary: summarise(lhr) };
}

function main() {
  const [out, preset, ...urls] = process.argv.slice(2);
  if (!out || !["mobile", "desktop"].includes(preset) || !urls.length) {
    console.error("usage: node lighthouse_run.cjs <out.json> <mobile|desktop> <url> [<url> ...]");
    process.exit(2);
  }
  const existing = fs.existsSync(out) ? JSON.parse(fs.readFileSync(out, "utf8")) : { runs: [] };
  for (const url of urls) {
    const { lhr, summary } = runOne(url, preset);
    existing.lighthouse_version = lhr.lighthouseVersion;
    existing.runs = existing.runs.filter((x) => !(x.url === summary.url && x.preset === preset));
    existing.runs.push(Object.assign({ preset, ran_at: lhr.fetchTime }, summary));
    console.log(preset, summary.url, JSON.stringify(summary.scores), JSON.stringify(summary.metrics));
  }
  fs.writeFileSync(out, JSON.stringify(existing, null, 2) + "\n");
}

main();
