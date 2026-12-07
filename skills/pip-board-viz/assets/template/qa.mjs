// 一次打包,批量出帧拼联系表:node qa.mjs <秒> <秒> ...  或  node qa.mjs range <起> <止> <步长>
// 产出 _work/qa/<帧号>.jpg、sheet_00.jpg…(每张 6×2 格)、manifest.json(闸门据此核对覆盖范围)
import { bundle } from "@remotion/bundler";
import { renderStill, selectComposition } from "@remotion/renderer";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

const args = process.argv.slice(2);
let secs = [];
if (args[0] === "range") {
  const [a, b, s] = args.slice(1).map(Number);
  for (let t = a; t <= b + 1e-6; t += s) secs.push(+t.toFixed(2));
} else secs = args.map(Number);
const out = path.resolve("_work/qa");
fs.rmSync(out, { recursive: true, force: true });
fs.mkdirSync(out, { recursive: true });
// 盘小:打包会把 public 整个复制进临时目录(aroll.mp4 近 2G),非 Windows 用符号链接、Windows 用硬链接/复制避免 EPERM
const qaPub = path.resolve("_work/qa_public");
fs.rmSync(qaPub, { recursive: true, force: true });
fs.mkdirSync(qaPub, { recursive: true });
const isWin = process.platform === "win32";
for (const f of fs.readdirSync("public")) {
  const src = path.resolve("public", f);
  const dst = path.join(qaPub, f);
  const st = fs.statSync(src);
  if (isWin) {
    if (st.isDirectory()) fs.cpSync(src, dst, { recursive: true });
    else {
      try { fs.linkSync(src, dst); }
      catch { fs.copyFileSync(src, dst); }
    }
  } else {
    fs.symlinkSync(src, dst);
  }
}
const serveUrl = await bundle({ entryPoint: path.resolve("src/index.ts"), publicDir: qaPub });
// 渲染服务不认符号链接:文件换成硬链接(同一块盘,不占空间),文件夹按实际内容复制(都很小)
const bp = path.join(serveUrl, "public");
for (const f of fs.readdirSync(bp)) {
  const d = path.join(bp, f);
  if (!fs.lstatSync(d).isSymbolicLink()) continue;
  const real = fs.realpathSync(d);
  fs.rmSync(d, { recursive: true, force: true });
  if (fs.statSync(real).isDirectory()) fs.cpSync(real, d, { recursive: true, dereference: true });
  else fs.linkSync(real, d);
}
const composition = await selectComposition({ serveUrl, id: process.env.COMP || "Main" });
const frames = [...new Set(secs.map((s) => Math.min(composition.durationInFrames - 1, Math.round(s * 30))))].sort((a, b) => a - b);
for (const frame of frames) {
  await renderStill({ composition, serveUrl, frame, output: path.join(out, `${String(frame).padStart(5, "0")}.jpg`), imageFormat: "jpeg", jpegQuality: 80, scale: 0.4 });
  process.stdout.write(".");
}
fs.writeFileSync(path.join(out, "manifest.json"), JSON.stringify({ comp: composition.id, frames }));
// 直接运行时用工具包 setup 建的 .venv 里的 python(渲染助手的子进程不转,它用自己在仓库外的环境)
let pyExe = isWin ? "python" : "python3";
if (!process.env.RENDER_HELPER && fs.existsSync(".pack_assets")) {
  const assetsDir = fs.readFileSync(".pack_assets", "utf8").trim();
  const venvPy = path.resolve(assetsDir, isWin ? "../../../.venv/Scripts/python.exe" : "../../../.venv/bin/python3");
  if (fs.existsSync(venvPy)) pyExe = venvPy;
}
const pyCode = `
import glob, os, sys
from PIL import Image, ImageDraw
out = sys.argv[1]
fs = sorted(glob.glob(os.path.join(out, "[0-9]*.jpg")))
w, h = 432, 768
cols, rows = 6, 2
for page in range(0, len(fs), cols * rows):
    S = Image.new("RGB", (w * cols, h * rows), "black")
    for i, f in enumerate(fs[page:page + cols * rows]):
        im = Image.open(f).convert("RGB").resize((w, h))
        d = ImageDraw.Draw(im)
        t = int(os.path.basename(f)[:5]) / 30
        d.rectangle([0, 0, 90, 26], fill=(0, 0, 0))
        d.text((6, 6), f"{t:.1f}s", fill=(255, 236, 138))
        S.paste(im, ((i % cols) * w, (i // cols) * h))
    S.save(os.path.join(out, f"sheet_{page // (cols * rows):02d}.jpg"), quality=82)
`;
execFileSync(pyExe, ["-c", pyCode, out], { stdio: "inherit" });
console.log("\nsheets:", path.join(out, "sheet_*.jpg"));
