#!/usr/bin/env python3
"""审查联系表（Windows/跨平台）：每秒抽一帧（只裁上半屏+头），9×4 一张，存 out/seq/sheet_<id>_N.jpg。
用法: review.py <工程> "C1-片名:c1" ["C2-片名:c2" ...]
"""
import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../tools"))  # noqa: E401,E702
try: import kit_python  # noqa: E701,F401
except ImportError: pass  # noqa: E701
import re
import shutil
import subprocess
from pathlib import Path
from PIL import Image, ImageDraw


KIT = Path(__file__).resolve().parents[3]


def main():
    if len(sys.argv) < 3:
        raise SystemExit('用法: review.py <工程> "C1-片名:c1" ...')
    p = Path(sys.argv[1]).resolve()
    specs = sys.argv[2:]
    npx = shutil.which("npx") or "npx"
    seq_win = KIT / "tools/remotion_seq_win.mjs"
    use_win_seq = os.name == "nt" and seq_win.is_file()
    bundle_dir = p / "out/bundle"
    if not use_win_seq:
        shutil.rmtree(bundle_dir, ignore_errors=True)
        subprocess.run([npx, "remotion", "bundle", "src/index.ts", "--out-dir", "out/bundle"], cwd=str(p), check=True)
    try:
        for spec in specs:
            comp_id, n = spec.split(":", 1)
            seq_dir = p / f"out/seq/{n}"
            shutil.rmtree(seq_dir, ignore_errors=True)
            seq_dir.mkdir(parents=True, exist_ok=True)
            if use_win_seq:
                subprocess.run(
                    ["node", str(seq_win), "--entry", "src/index.ts", "--comp", comp_id,
                     "--out", f"out/seq/{n}", "--nth", "30", "--scale", "0.3"],
                    cwd=str(p), check=True,
                )
            else:
                subprocess.run(
                    [npx, "remotion", "render", "out/bundle", comp_id, f"out/seq/{n}",
                     "--sequence", "--every-nth-frame=30", "--image-format=jpeg",
                     "--scale=0.3", "--muted", "--concurrency=6", "--log=error"],
                    cwd=str(p), check=True,
                )
            fs = sorted(seq_dir.glob("*.jpeg"), key=lambda f: int(re.findall(r"(\d+)", f.name)[-1]))
            w, h = 324, 400
            for part in range(0, len(fs), 36):
                ch = fs[part:part + 36]
                o = Image.new("RGB", (w * 9, h * 4), "black")
                d = ImageDraw.Draw(o)
                for i, f in enumerate(ch):
                    o.paste(Image.open(f).crop((0, 0, w, h)), ((i % 9) * w, (i // 9) * h))
                    d.text(((i % 9) * w + 6, (i // 9) * h + 4), f"{part + i}s", fill=(255, 255, 0))
                o.save(p / f"out/seq/sheet_{n}_{part // 36}.jpg", quality=80)
            print(n, len(fs), "帧 →", f"out/seq/sheet_{n}_*.jpg")
    finally:
        shutil.rmtree(bundle_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
