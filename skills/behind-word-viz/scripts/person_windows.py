#!/usr/bin/env python3
"""只在背后大字时段抠像（原生分辨率）：按 src/behind.ts 的时段（前后各 0.2s、重叠合并，和 PersonFront 一致）
从 public/aroll_<id>.mp4 切出每段 → Vision 分割 → public/person_<id>_w<i>.webm（VP9 alpha）。
Clip 传 matte="windows" 时 PersonFront 用这些分段文件（startFrom 0）。
整条 1080 抠像太慢，只按大字时段分段抠像。
关键帧每 15 帧一个（-g 15）：1080 alpha 层只有段首关键帧时，渲染每取一帧都要从段首解码（2.7s/帧），并发下超时（11-16）。
用法: person_windows.py <工程> <id>"""
import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../tools"))  # noqa: E401,E702
try: import kit_python  # noqa: E701,F401  没进 .venv 时自动转过去，见 tools/kit_python.py
except ImportError: pass  # noqa: E701
import json, re, subprocess, sys
from pathlib import Path
P, n = Path(sys.argv[1]), sys.argv[2]
SK = Path(__file__).parent
T = (P / "src/behind.ts").read_text(encoding="utf-8")
specs = json.loads(re.search(rf"BEHIND_{n.upper()}: BehindSpec\[\] = (\[.*?\]);", T, re.S).group(1))
wins = sorted((max(0, s["from_"] - 0.2), s["to"] + 0.2) for s in specs)
merged = []
for a, b in wins:
    if merged and a <= merged[-1][1]: merged[-1][1] = max(merged[-1][1], b)
    else: merged.append([a, b])
src = P / f"public/aroll_{n}.mp4"
W, H = map(int, subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0", str(src)],
                               capture_output=True, text=True).stdout.strip().split(","))
FPS = 30
import shutil
use_win = os.name == "nt" or not shutil.which("swift")
for i, (a, b) in enumerate(merged):
    f0 = round(a * FPS); nf = round((b - a) * FPS)
    seg = P / f"_work/win_{n}_{i}.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{f0 / FPS:.6f}", "-i", str(src), "-frames:v", str(nf), "-an",
                    "-c:v", "libx264", "-crf", "12", "-preset", "fast", str(seg)], check=True)
    seg_cmd = [sys.executable, str(SK / "seg_win.py"), str(seg), str(W), str(H)] if use_win else ["swift", str(SK / "seg.swift"), str(seg), str(W), str(H)]
    seg_raw = subprocess.Popen(seg_cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    out = P / f"public/person_{n}_w{i}.webm"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(seg), "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                    "-filter_complex", f"[1:v]gblur=sigma={1.2 * W / 720:.2f},format=gray[m];[0:v][m]alphamerge,format=yuva420p[v]", "-map", "[v]", "-an",
                    "-c:v", "libvpx-vp9", "-b:v", "8M", "-g", "15", "-deadline", "good", "-cpu-used", "4", "-row-mt", "1", "-auto-alt-ref", "0", str(out)],
                   stdin=seg_raw.stdout, check=True)
    seg_raw.wait(); seg.unlink()
    print(f"w{i}: {a:.2f}-{b:.2f}s {nf} 帧 → {out.name}")
