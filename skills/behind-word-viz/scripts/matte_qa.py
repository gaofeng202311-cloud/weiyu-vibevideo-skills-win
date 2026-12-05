#!/usr/bin/env python3
"""用法: matte_qa.py <工程> <id>...
抠像检查：在每段背后大字时间里抽帧，比较人物层（webm 带 alpha）和口播画面同一帧：
人物区域（alpha>200）里两者像素差应接近 0；差大 = 帧没对齐（会有重影）。同时统计遮罩面积突变（抠丢一块）。"""
import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../tools"))  # noqa: E401,E702
try: import kit_python  # noqa: E701,F401  没进 .venv 时自动转过去，见 tools/kit_python.py
except ImportError: pass  # noqa: E701
import json, os, re, subprocess, sys, numpy as np
os.chdir(sys.argv[1])
T = open("src/behind.ts").read()
def frames(src, t, alpha):
    pre = min(2.0, t)
    args = ["ffmpeg", "-v", "error", "-ss", f"{t - pre:.3f}"] + (["-c:v", "libvpx-vp9"] if alpha else []) + ["-i", src, "-ss", f"{pre:.3f}", "-frames:v", "1",
            "-vf", "scale=360:640", "-f", "rawvideo", "-pix_fmt", "rgba" if alpha else "rgb24", "-"]
    b = subprocess.run(args, capture_output=True).stdout
    return None if not b else np.frombuffer(b, dtype=np.uint8).reshape(640, 360, 4 if alpha else 3).astype(int)
bad = 0
for n in sys.argv[2:]:
    specs = json.loads(re.search(rf"BEHIND_{n.upper()}: BehindSpec\[\] = (\[.*?\]);", T).group(1))
    rows = []
    for sp in specs:
        a, b = sp["from_"], sp["to"]
        areas = []
        dur = json.load(open(f"_work/{n}_segs.json"))["duration"]
        for t in np.linspace(a + 0.05, min(b, dur - 0.25) - 0.05, 5):
            p = frames(f"public/person_{n}.webm", t, True); v = frames(f"public/aroll_{n}.mp4", t, False)
            if p is None or v is None: print('  读不到帧', n, t); continue
            m = p[:, :, 3] > 200
            d = np.abs(p[:, :, :3] - v).mean(2)[m].mean() if m.sum() > 500 else -1
            areas.append(m.mean()); rows.append((sp["zh"], round(t, 2), float(round(d, 1)), round(m.mean(), 3)))
        jump = max(areas) - min(areas)
        flag = any(r[2] > 12 for r in rows[-5:]) or jump > 0.12
        bad += flag
        print(f"{n} {sp['zh']:8} {a:6.2f}-{b:6.2f} 像素差 {[r[2] for r in rows[-5:]]} 人物面积 {min(areas):.2f}-{max(areas):.2f} {'❌' if flag else 'ok'}")
print("有问题", bad)
