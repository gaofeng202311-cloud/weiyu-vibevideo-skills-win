#!/usr/bin/env python3
"""按 src 里用到的字裁猴尊宋体（标题/大字/标签）和思源黑体常规（字幕），文件名带内容哈希，写 src/fontVersion.ts。
每次改文案、加背后大字、改字幕后都要重跑，否则新字静默回退成黑体。
用法: subset_font.py <工程>
"""
import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../tools"))  # noqa: E401,E702
try: import kit_python  # noqa: E701,F401
except ImportError: pass  # noqa: E701
import glob
import hashlib
import re
import subprocess
from pathlib import Path

ASSETS_FONTS = Path(__file__).resolve().parents[1] / "assets/fonts"


def main():
    if len(sys.argv) < 2:
        raise SystemExit("用法: subset_font.py <工程>")
    p = Path(sys.argv[1]).resolve()
    (p / "_work").mkdir(parents=True, exist_ok=True)
    (p / "public/fonts").mkdir(parents=True, exist_ok=True)

    txt = "".join(Path(f).read_text(encoding="utf-8") for f in glob.glob(str(p / "src/*.ts*")))
    chars = set(re.findall(r"[^\x00-\x1f]", txt)) | {chr(c) for c in range(32, 127)} | set("×→—·")
    chars_file = p / "_work/chars.txt"
    chars_file.write_text("".join(sorted(chars)), encoding="utf-8")

    fonts = {"houzun": ASSETS_FONTS / "猴尊宋体.ttf", "sub": ASSETS_FONTS / "SourceHanSansCN-Regular.otf"}
    names = {}
    for k, src in fonts.items():
        if not src.exists():
            raise SystemExit(f"缺字体 {src}")
        prefix = "houzun" if k == "houzun" else "sub_cn"
        tmp = p / f"public/fonts/_{k}.woff2"
        subprocess.run(
            [sys.executable, "-m", "fontTools.subset", str(src),
             f"--text-file={chars_file}", "--flavor=woff2", f"--output-file={tmp}"],
            check=True,
        )
        h = hashlib.sha1(tmp.read_bytes()).hexdigest()[:8]
        name = f"{prefix}-{h}.woff2"
        for old in (p / "public/fonts").glob(f"{prefix}-*.woff2"):
            if old.name != name:
                old.unlink()
        target = p / "public/fonts" / name
        os.replace(tmp, target)
        names[k] = name
    (p / "src/fontVersion.ts").write_text(
        f'export const FONT_V = {{ houzun: "{names["houzun"]}", sub: "{names["sub"]}" }};\n',
        encoding="utf-8",
    )
    print("字体裁剪", len(chars), "字 →", names)


if __name__ == "__main__":
    main()
