#!/usr/bin/env python3
"""竖屏 A-roll 抽 8 帧拼 4×2 网格（每格画 10% 线），读人脸中心 → config.ts 的 FACE_X / FACE_Y。
用法: face_grid_v.py <aroll.mp4> <out.jpg>
"""
import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../tools"))  # noqa: E401,E702
try: import kit_python  # noqa: E701,F401
except ImportError: pass  # noqa: E701
import subprocess


def main():
    if len(sys.argv) != 3:
        raise SystemExit("用法: face_grid_v.py <aroll.mp4> <out.jpg>")
    src, out = sys.argv[1], sys.argv[2]
    dur = float(subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", src],
        check=True, capture_output=True, text=True,
    ).stdout.strip())
    step = dur / 9.0
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-i", src,
         "-vf", f"fps=1/{step},scale=270:480,drawgrid=w=27:h=48:t=1:c=red@0.6,tile=4x2",
         "-frames:v", "1", out],
        check=True,
    )
    print(f"每格 = 画面 10% (x 108px, y 192px): {out}")


if __name__ == "__main__":
    main()
