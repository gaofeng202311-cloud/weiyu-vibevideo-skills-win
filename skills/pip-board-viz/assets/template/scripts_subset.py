#!/usr/bin/env python3
"""改了文案或字幕后重跑：按工程用字重新子集化猴尊宋体（标题、重点字）和思源黑体（字幕）。"""
import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../../tools"))  # noqa: E401,E702
try:
    _pa = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".pack_assets")
    if os.path.isfile(_pa):
        sys.path.append(os.path.join(open(_pa, encoding="utf-8").read().strip(), "../../../tools"))
except OSError:
    pass
try: import kit_python  # noqa: E701,F401
except ImportError: pass  # noqa: E701
import glob
import subprocess
import time
from pathlib import Path


def main():
    p = Path(__file__).resolve().parent
    assets_env = os.environ.get("PIP_BOARD_ASSETS", "").strip()
    if assets_env:
        assets = Path(assets_env)
    elif (p / ".pack_assets").is_file():
        assets = Path((p / ".pack_assets").read_text(encoding="utf-8").strip())
    else:
        raise SystemExit("找不到风格包字体，请设置 PIP_BOARD_ASSETS 或检查 .pack_assets")
    if not (assets / "fonts").is_dir():
        raise SystemExit(f"找不到风格包字体目录: {assets / 'fonts'}")

    (p / "_work").mkdir(parents=True, exist_ok=True)
    (p / "public/fonts").mkdir(parents=True, exist_ok=True)

    chars = set()
    for pattern in ("src/**/*.ts*", "_work/subtitles.json", "src/**/title.json"):
        for f in glob.glob(str(p / pattern), recursive=True):
            chars |= set(Path(f).read_text(encoding="utf-8"))
    chars |= {chr(c) for c in range(32, 127)} | set("“”‘’？！，。、：；（）…·—万+")
    chars_file = p / "_work/chars.txt"
    chars_file.write_text("".join(sorted(chars)), encoding="utf-8")

    subprocess.run(
        [sys.executable, "-m", "fontTools.subset", str(assets / "fonts/猴尊宋体.ttf"),
         f"--text-file={chars_file}", "--flavor=woff2",
         f"--output-file={p / 'public/fonts/houzun.woff2'}", "--layout-features=*"],
        check=True,
    )
    subprocess.run(
        [sys.executable, "-m", "fontTools.subset", str(assets / "fonts/SourceHanSansCN-Regular.otf"),
         f"--text-file={chars_file}", "--flavor=woff2",
         f"--output-file={p / 'public/fonts/sub_cn.woff2'}", "--layout-features=*"],
        check=True,
    )
    (p / "src/fontVersion.ts").write_text(f'export const FONT_V = "{int(time.time())}";\n', encoding="utf-8")
    print(f"字体裁剪 {len(chars)} 字 → houzun.woff2, sub_cn.woff2")


if __name__ == "__main__":
    main()
