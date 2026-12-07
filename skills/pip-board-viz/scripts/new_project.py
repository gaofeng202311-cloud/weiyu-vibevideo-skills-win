#!/usr/bin/env python3
"""圆窗关系图工程创建/接入（Windows/跨平台，替代 new_project.sh）：
用法:
  new_project.py <工程目录> --input <输入目录> [--title "第一行|第二行|english"]
  new_project.py <工程目录> --cut-first [--title "..."]
  new_project.py <工程目录> --adopt [--title "..."]
"""
import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../tools"))  # noqa: E401,E702
try: import kit_python  # noqa: E701,F401
except ImportError: pass  # noqa: E701
import argparse
import json
import re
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


def write_title(p, title):
    if not title:
        return
    parts = (title.split("|") + ["", "", ""])[:3]
    (p / "src/title.json").write_text(
        json.dumps({"l1": parts[0], "l2": parts[1], "en": parts[2].lower()}, ensure_ascii=False),
        encoding="utf-8",
    )


def attach(p):
    subprocess.run([sys.executable, str(SK / "scripts/check_input.py"), str(p)], check=True)
    fr_out = subprocess.run(
        ["ffprobe", "-v", "error", "-count_packets", "-select_streams", "v:0",
         "-show_entries", "stream=nb_read_packets", "-of", "csv=p=0", str(p / "public/aroll.mp4")],
        check=True, capture_output=True, text=True,
    ).stdout.strip()
    frames = int(fr_out.split(",")[0])
    cfg_path = p / "src/config.ts"
    cfg_text = re.sub(r"DURATION_FRAMES\s*=\s*\d+", f"DURATION_FRAMES = {frames}", cfg_path.read_text(encoding="utf-8"))
    cfg_path.write_text(cfg_text, encoding="utf-8")
    print(f"片长 {frames} 帧")
    subprocess.run([sys.executable, str(SK / "scripts/face_track.py"), str(p / "public/aroll.mp4"), str(p / "src/faceTrack.json")], check=True)
    subprocess.run([sys.executable, str(p / "scripts_subset.py")], check=True, stdout=subprocess.DEVNULL)
    print("字体已子集化")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    ap.add_argument("--input", dest="input_dir")
    ap.add_argument("--title", default="")
    ap.add_argument("--cut-first", action="store_true")
    ap.add_argument("--adopt", action="store_true")
    args = ap.parse_args()

    p = Path(args.project).resolve()
    if args.adopt:
        if not (p / "src/pipkit.tsx").is_file():
            raise SystemExit(f"不是圆窗工程: {p}")
        write_title(p, args.title)
        attach(p)
        print(f'✓ 口播已接入。预览: cd "{p}" && npx remotion studio --port 3137')
        return

    mode = "cut" if args.cut_first else "input"
    if mode == "input":
        if not args.input_dir or not Path(args.input_dir).is_dir():
            raise SystemExit("用法: new_project.py <工程> --input <目录> | --cut-first | --adopt")
        input_dir = Path(args.input_dir).resolve()
        subprocess.run([sys.executable, str(SK / "scripts/check_input.py"), str(input_dir)], check=True)
    else:
        input_dir = None

    if p.exists():
        raise SystemExit(f"目标已存在: {p}")
    p.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(SK / "assets/template", p)
    for sub in ("public/sfx", "public/img", "public/fonts", "_work", "out"):
        (p / sub).mkdir(parents=True, exist_ok=True)
    (p / ".pack_assets").write_text(str((SK / "assets").resolve()) + "\n", encoding="utf-8")
    shutil.copy2(SK / "assets/fonts/Cherolina.otf", p / "public/fonts/Cherolina.otf")

    want = json.loads((p / "package.json").read_text(encoding="utf-8"))["dependencies"]["remotion"]
    seed = find_seed_node_modules(want)
    if seed:
        print(f"依赖已从 {seed.parent.name} 克隆")
        copy_node_modules(seed, p / "node_modules")
    else:
        npm = shutil.which("npm") or "npm"
        subprocess.run([npm, "i", "--silent", "--no-audit", "--no-fund"], cwd=str(p), check=True)

    subprocess.run([sys.executable, str(KIT / "tools/gate.py"), "style", str(p), "pip-board"], check=True)
    subprocess.run([sys.executable, str(SK / "scripts/prep_sfx.py"), str(p)], check=True)
    write_title(p, args.title)

    if mode == "input":
        shutil.copy2(input_dir / "public/aroll.mp4", p / "public/aroll.mp4")
        shutil.copy2(input_dir / "_work/tokens.txt", p / "_work/tokens.txt")
        shutil.copy2(input_dir / "_work/subtitles.json", p / "_work/subtitles.json")
        attach(p)
    else:
        subprocess.run([sys.executable, str(p / "scripts_subset.py")], check=True, stdout=subprocess.DEVNULL)
        print("字体已子集化")

    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=str(p), check=True)
    print(f"git 仓库: {p}")
    if mode == "cut":
        print(f'✓ 工程就绪。下一步 rc_ingest.py <视频> "{p}"；rc_finalize.py "{p}" c1 --target pip 之后运行 new_project.py "{p}" --adopt')
    else:
        print(f'✓ 工程就绪。预览: cd "{p}" && npx remotion studio --port 3137')


if __name__ == "__main__":
    main()
