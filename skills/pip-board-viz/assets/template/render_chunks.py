#!/usr/bin/env python3
"""分段渲染(可续跑): 每段 1800 帧, 画面静音渲, 最后拼接 + 接 Remotion 混音(人声+音效)输出 out/成片.mp4。"""
import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../../tools"))  # noqa: E401,E702
try:
    _pa = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".pack_assets")
    if os.path.isfile(_pa):
        sys.path.append(os.path.join(open(_pa, encoding="utf-8").read().strip(), "../../../tools"))
except OSError:
    pass
try: import kit_python  # noqa: E701,F401
except ImportError: pass  # noqa: E701
import re
import shutil
import subprocess
from pathlib import Path


def main():
    p = Path(__file__).resolve().parent
    cfg = (p / "src/config.ts").read_text(encoding="utf-8")
    m = re.search(r"DURATION_FRAMES\s*=\s*(\d+)", cfg)
    if not m:
        raise SystemExit("src/config.ts 找不到 DURATION_FRAMES")
    total = int(m.group(1))
    step = 1800
    conc = os.environ.get("CONCURRENCY", "6")
    chunks_dir = p / "out/chunks"
    chunks_dir.mkdir(parents=True, exist_ok=True)
    npx = shutil.which("npx") or "npx"

    list_lines = []
    idx = 0
    for s in range(0, total, step):
        e = min(s + step - 1, total - 1)
        chunk = chunks_dir / f"c{idx:02d}.mp4"
        if not (chunk.is_file() and chunk.stat().st_size > 0):
            print(f"== chunk {idx} frames {s}-{e}", flush=True)
            tmp = chunks_dir / f"c{idx:02d}.mp4.tmp.mp4"
            subprocess.run(
                [npx, "remotion", "render", "Main", str(tmp), f"--frames={s}-{e}",
                 f"--concurrency={conc}", "--crf=18", "--muted", "--codec=h264", "--color-space=bt709"],
                cwd=str(p), check=True,
            )
            os.replace(tmp, chunk)
        list_lines.append(f"file '{chunk.name}'\n")
        idx += 1

    list_txt = chunks_dir / "list.txt"
    list_txt.write_text("".join(list_lines), encoding="utf-8")
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(list_txt),
         "-c", "copy", str(chunks_dir / "video.mp4")],
        check=True,
    )
    mix_wav = p / "out/mix.wav"
    if not (mix_wav.is_file() and mix_wav.stat().st_size > 0):
        subprocess.run(
            [npx, "remotion", "render", "Main", str(mix_wav), "--codec=wav", "--concurrency=1"],
            cwd=str(p), check=True,
        )
    out_mp4 = p / "out/成片.mp4"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-i", str(chunks_dir / "video.mp4"), "-i", str(mix_wav),
         "-map", "0:v", "-map", "1:a", "-c:v", "copy",
         "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
         "-af", "alimiter=limit=0.89:attack=2:release=50:level=disabled",
         "-c:a", "aac", "-b:a", "256k", "-shortest", "-movflags", "+faststart", str(out_mp4)],
        check=True,
    )
    print("DONE")


if __name__ == "__main__":
    main()
