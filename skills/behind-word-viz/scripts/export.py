#!/usr/bin/env python3
"""导出成片（Windows/跨平台）：画面 + 人声 + 音效 + BGM，渲染后校验音画同步并拷到目标目录。
用法: export.py <工程> <输出目录> "C1-片名:文件名" ["C2-片名:文件名" ...]
"""
import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../tools"))  # noqa: E401,E702
try: import kit_python  # noqa: E701,F401
except ImportError: pass  # noqa: E701
import datetime
import shutil
import subprocess
from pathlib import Path

SK = Path(__file__).resolve().parent


def main():
    if len(sys.argv) < 4:
        raise SystemExit('用法: export.py <工程> <输出目录> "C1-片名:文件名" ...')
    p = Path(sys.argv[1]).resolve()
    dst = Path(sys.argv[2]).resolve()
    specs = sys.argv[3:]
    dst.mkdir(parents=True, exist_ok=True)
    (p / "out/final").mkdir(parents=True, exist_ok=True)

    npx = shutil.which("npx") or "npx"
    bundle_dir = p / "out/bundle"
    shutil.rmtree(bundle_dir, ignore_errors=True)
    subprocess.run([npx, "remotion", "bundle", "src/index.ts", "--out-dir", "out/bundle"], cwd=str(p), check=True)

    jpgq = os.environ.get("JPGQ", "95")
    conc = os.environ.get("CONC", "3")
    timeout = os.environ.get("TIMEOUT", "120000")

    try:
        for spec in specs:
            comp_id, name = spec.split(":", 1)
            print(f"== {name} {datetime.datetime.now().strftime('%H:%M:%S')}", flush=True)
            out_mp4 = p / f"out/final/{name}.mp4"
            r = subprocess.run(
                [
                    npx, "remotion", "render", "out/bundle", comp_id, f"out/final/{name}.mp4",
                    "--codec=h264", "--color-space=bt709", "--crf=16", f"--jpeg-quality={jpgq}",
                    "--offthreadvideo-cache-size-in-bytes=2000000000",
                    "--audio-codec=aac", "--audio-bitrate=320k",
                    f"--concurrency={conc}", f"--timeout={timeout}", "--log=error",
                ],
                cwd=str(p),
            )
            if r.returncode != 0:
                print(f"FAIL {name}")
                continue
            cid = comp_id.split("-", 1)[0].lower()
            sync = subprocess.run(
                [sys.executable, str(SK / "fix_av_sync.py"), str(out_mp4), str(p / f"public/aroll_{cid}.mp4")],
            )
            if sync.returncode != 0:
                print(f"FAIL sync {name}")
                continue
            shutil.copy2(out_mp4, dst / f"{name}.mp4")
            out_mp4.unlink()
            print(f"-- done {name} {datetime.datetime.now().strftime('%H:%M:%S')}", flush=True)
    finally:
        shutil.rmtree(bundle_dir, ignore_errors=True)
    print("ALLDONE")


if __name__ == "__main__":
    main()
