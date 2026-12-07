#!/usr/bin/env python3
"""抠像（Windows/跨平台）：口播 + 人像分割遮罩 → 只有人物的透明 webm（VP9 alpha），边缘 1.2px 羽化。
用法: person.py <工程> <id>
"""
import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../tools"))  # noqa: E401,E702
try: import kit_python  # noqa: E701,F401
except ImportError: pass  # noqa: E701
import shutil
import subprocess
from pathlib import Path

SK = Path(__file__).resolve().parent


def main():
    if len(sys.argv) != 3:
        raise SystemExit("用法: person.py <工程> <id>")
    p, cid = Path(sys.argv[1]).resolve(), sys.argv[2]
    matte_dir = p / "_work/matte"
    matte_dir.mkdir(parents=True, exist_ok=True)
    busy = matte_dir / f".busy_{cid}"
    busy.write_text("", encoding="utf-8")

    aroll = p / f"public/aroll_{cid}.mp4"
    out_webm = p / f"public/person_{cid}.webm"
    log_path = matte_dir / f"seg_{cid}.log"
    use_win = os.name == "nt" or not shutil.which("swift")
    seg_cmd = [sys.executable, str(SK / "seg_win.py"), str(aroll), "720", "1280"] if use_win else ["swift", str(SK / "seg.swift"), str(aroll), "720", "1280"]

    try:
        with open(log_path, "wb") as log_f:
            seg_proc = subprocess.Popen(seg_cmd, stdout=subprocess.PIPE, stderr=log_f)
            try:
                ff = subprocess.run(
                    [
                        "ffmpeg", "-v", "error", "-y",
                        "-i", str(aroll),
                        "-f", "rawvideo", "-pix_fmt", "gray", "-s", "720x1280", "-r", "30", "-i", "-",
                        "-filter_complex", "[0:v]scale=720:1280,fps=30[b];[1:v]gblur=sigma=1.2,format=gray[m];[b][m]alphamerge,format=yuva420p[v]",
                        "-map", "[v]", "-an",
                        "-c:v", "libvpx-vp9", "-b:v", "2M", "-deadline", "good", "-cpu-used", "4", "-row-mt", "1", "-auto-alt-ref", "0",
                        str(out_webm),
                    ],
                    stdin=seg_proc.stdout,
                )
            finally:
                if seg_proc.stdout:
                    seg_proc.stdout.close()
            seg_rc = seg_proc.wait()
            if seg_rc != 0 or ff.returncode != 0:
                raise SystemExit(f"抠像失败 (seg={seg_rc}, ffmpeg={ff.returncode})，查看 {log_path}")
        print(f"done {cid}")
    finally:
        if busy.exists():
            busy.unlink()


if __name__ == "__main__":
    main()
