#!/usr/bin/env python3
"""HDR → SDR BT.709 (Windows/跨平台 FFmpeg 色调映射，替代 macOS to_sdr.swift + to_sdr.sh)。
用法: to_sdr.py <原视频> <输出.mp4> [起始秒 时长秒]
"""
import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../tools"))  # noqa: E401,E702
try: import kit_python  # noqa: E701,F401  没进 .venv 时自动转过去，见 tools/kit_python.py
except ImportError: pass  # noqa: E701
import subprocess
from pathlib import Path


def probe_transfer(src):
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=color_transfer", "-of", "csv=p=0", str(src)],
        capture_output=True, text=True,
    )
    return r.stdout.strip().splitlines()[0] if r.returncode == 0 and r.stdout.strip() else ""


def main():
    if len(sys.argv) not in (3, 5):
        raise SystemExit("用法: to_sdr.py <原视频> <输出.mp4> [起始秒 时长秒]")
    src = Path(sys.argv[1])
    dst = Path(sys.argv[2])
    dst.parent.mkdir(parents=True, exist_ok=True)
    trim = ["-ss", sys.argv[3]] if len(sys.argv) == 5 else []
    dur = ["-t", sys.argv[4]] if len(sys.argv) == 5 else []

    transfer = probe_transfer(src)
    if transfer in ("arib-std-b67", "smpte2084"):
        vf = (
            f"zscale=pin=bt2020:min=bt2020nc:tin={transfer}:t=linear:npl=100,"
            "format=gbrpf32le,zscale=p=bt709,tonemap=hable:desat=0,"
            "zscale=t=bt709:m=bt709:r=tv,format=yuv420p"
        )
    else:
        vf = "format=yuv420p"

    cmd = [
        "ffmpeg", "-v", "error", "-y",
        *trim, "-i", str(src), *dur,
        "-map", "0:v:0", "-map", "0:a:0?",
        "-vf", vf,
        "-c:v", "libx264", "-preset", "medium", "-crf", "12",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
        "-c:a", "aac", "-b:a", "320k", "-movflags", "+faststart",
        str(dst),
    ]
    subprocess.run(cmd, check=True)
    print(f"✅ SDR: {dst}")


if __name__ == "__main__":
    main()
