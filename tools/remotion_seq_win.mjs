// Cross-platform Remotion frame-sequence renderer using renderStill (bypasses inline-audio-mixing EINVAL on Windows).
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
import { pathToFileURL } from "node:url";

const argv = process.argv.slice(2);
const opts = {};
for (let i = 0; i < argv.length; i += 2) {
  const k = argv[i].replace(/^--/, "");
  opts[k] = argv[i + 1];
}

const entry = path.resolve(opts.entry || "src/index.ts");
const compId = opts.comp;
const outDir = path.resolve(opts.out);
const nth = Math.max(1, Number(opts.nth || "30"));
const scale = Number(opts.scale || "0.3");
const inputProps = opts["props-json"] ? JSON.parse(opts["props-json"]) : {};
const publicDir = opts["public-dir"] ? path.resolve(opts["public-dir"]) : undefined;

if (!compId || !opts.out) {
  console.error("Usage: node remotion_seq_win.mjs --entry <src/index.ts> --comp <id> --out <dir> --nth <N> --scale <S> [--props-json <json>] [--public-dir <dir>]");
  process.exit(2);
}

const req = createRequire(path.resolve("package.json"));
const { bundle } = await import(pathToFileURL(req.resolve("@remotion/bundler")).href);
const { openBrowser, renderStill, selectComposition } = await import(pathToFileURL(req.resolve("@remotion/renderer")).href);

fs.rmSync(outDir, { recursive: true, force: true });
fs.mkdirSync(outDir, { recursive: true });

let serveUrl = null;
let browser = null;
try {
  serveUrl = await bundle({
    entryPoint: entry,
    ...(publicDir ? { publicDir } : {}),
  });
  const composition = await selectComposition({ serveUrl, id: compId, inputProps });
  browser = await openBrowser("chrome");
  for (let frame = 0; frame < composition.durationInFrames; frame += nth) {
    await renderStill({
      composition,
      serveUrl,
      frame,
      output: path.join(outDir, `element-${String(frame).padStart(5, "0")}.jpeg`),
      imageFormat: "jpeg",
      jpegQuality: 80,
      scale,
      inputProps,
      puppeteerInstance: browser,
    });
  }
} finally {
  if (browser) {
    try { await browser.close({ silent: false }); } catch {}
  }
  if (serveUrl) {
    try { fs.rmSync(serveUrl, { recursive: true, force: true }); } catch {}
  }
}
