#!/usr/bin/env python3
"""用法: new_project.py <工程目录>
建 Remotion 竖屏工程（人后大字风）：拷模板、复用/安装 node_modules、生成占位口播、独立 git init。
"""
import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../tools"))  # noqa: E401,E702
try: import kit_python  # noqa: E701,F401
except ImportError: pass  # noqa: E701
import json
import shutil
import subprocess
from pathlib import Path

SK = Path(__file__).resolve().parents[1]
KIT = SK.parents[1]


def copy_node_modules(src, dst):
    if os.name == "nt" and shutil.which("robocopy"):
        r = subprocess.run(
            ["robocopy", str(src), str(dst), "/E", "/MT:16", "/NFL", "/NDL", "/NJH", "/NJS", "/NC", "/NS", "/NP"],
            capture_output=True, text=True,
        )
        if r.returncode < 8:
            return
    shutil.copytree(src, dst, symlinks=True)


def find_seed_node_modules(want_ver):
    for d in sorted((KIT / "projects").glob("*/node_modules")):
        pkg = d / "remotion/package.json"
        if pkg.is_file():
            try:
                ver = json.loads(pkg.read_text(encoding="utf-8")).get("version")
                if ver == want_ver:
                    return d
            except Exception:
                pass
    return None


def main():
    if len(sys.argv) < 2:
        raise SystemExit("用法: new_project.py <工程目录>")
    p = Path(sys.argv[1]).resolve()
    if p.exists():
        raise SystemExit(f"✗ {p} 已存在")

    p.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(SK / "assets/template", p)
    (p / "public/sfx").mkdir(parents=True, exist_ok=True)
    (p / "public/fonts").mkdir(parents=True, exist_ok=True)
    for wav in (SK / "assets/sfx").glob("*.wav"):
        shutil.copy2(wav, p / "public/sfx" / wav.name)
    shutil.copy2(SK / "assets/fonts/Cherolina.otf", p / "public/fonts/Cherolina.otf")

    want = json.loads((p / "package.json").read_text(encoding="utf-8"))["dependencies"]["remotion"]
    seed = find_seed_node_modules(want)
    if seed:
        print(f"复用 {seed.parent.name} 的 node_modules...")
        copy_node_modules(seed, p / "node_modules")
    else:
        npm = shutil.which("npm") or "npm"
        subprocess.run([npm, "i", "--no-audit", "--no-fund"], cwd=str(p), check=True)

    # 占位口播（灰底静音 40s）：让模板开箱就能在 Studio 里预览；放真口播时会被覆盖
    subprocess.run(
        [
            "ffmpeg", "-v", "error", "-y",
            "-f", "lavfi", "-i", "color=c=0x3a3f4a:s=720x1280:r=30",
            "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
            "-t", "40", "-c:v", "libx264", "-preset", "veryfast", "-c:a", "aac",
            str(p / "public/aroll_c1.mp4"),
        ],
        check=True,
    )
    subprocess.run([sys.executable, str(SK / "scripts/subset_font.py"), str(p)], check=True, stdout=subprocess.DEVNULL)
    subprocess.run(["git", "init", "-q"], cwd=str(p), check=True)
    top = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=str(p), capture_output=True, text=True, check=True).stdout.strip()
    print(f"✅ {p}（git 顶层: {top}）")


if __name__ == "__main__":
    main()
