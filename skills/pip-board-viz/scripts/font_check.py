#!/usr/bin/env python3
"""检查工程字体子集：python3 font_check.py <工程目录> [--check]。

默认缺字时自动重跑 scripts_subset.sh；--check 只检查不改文件，有缺字退出码为 1（闸门用）。
"""
import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../tools"))  # noqa: E401,E702
try: import kit_python  # noqa: E701,F401  没进 .venv 时自动转过去，见 tools/kit_python.py
except ImportError: pass  # noqa: E701
import glob
import subprocess
import sys
from pathlib import Path

from fontTools.ttLib import TTFont

ARGS = [a for a in sys.argv[1:] if a != "--check"]
CHECK_ONLY = "--check" in sys.argv[1:]
P = Path(ARGS[0] if ARGS else ".").resolve()


def used():
    chars = set()
    for pattern in ("src/**/*.ts*", "_work/subtitles.json", "src/**/title.json"):
        for f in glob.glob(str(P / pattern), recursive=True):
            chars |= set(Path(f).read_text(encoding="utf-8"))
    return {c for c in chars if ord(c) > 0x2e80}


def missing(font):
    cmap = set(TTFont(P / "public/fonts" / font).getBestCmap())
    return sorted(c for c in used() if ord(c) not in cmap)


def report():
    return {font: missing(font) for font in ("houzun.woff2", "sub_cn.woff2")}


result = report()
if any(result.values()) and not CHECK_ONLY:
    print("缺字，重跑 scripts_subset")
    if (P / "scripts_subset.py").is_file():
        subprocess.run([sys.executable, str(P / "scripts_subset.py")], check=True)
    else:
        subprocess.run(["zsh", str(P / "scripts_subset.sh")], check=True)
    result = report()
if any(result.values()):
    for font, chars in result.items():
        if chars:
            print(f"⚠️ {font} 仍缺 {len(chars)} 字：{''.join(chars)}")
    sys.exit(1 if CHECK_ONLY else 0)
else:
    print("✓ 字体子集齐全")
