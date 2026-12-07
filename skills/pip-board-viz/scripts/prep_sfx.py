#!/usr/bin/env python3
"""用法: prep_sfx.py <工程目录>  把本风格包 assets/sfx 里的音效复制到工程 public/sfx。"""
import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../tools"))  # noqa: E401,E702
try: import kit_python  # noqa: E701,F401
except ImportError: pass  # noqa: E701
import shutil
from pathlib import Path

SK = Path(__file__).resolve().parents[1]


def main():
    if len(sys.argv) < 2:
        raise SystemExit("用法: prep_sfx.py <工程目录>")
    p = Path(sys.argv[1]).resolve()
    dst = p / "public/sfx"
    dst.mkdir(parents=True, exist_ok=True)
    count = 0
    for wav in (SK / "assets/sfx").glob("*.wav"):
        shutil.copy2(wav, dst / wav.name)
        count += 1
    print(f"音效已复制 {count} 个 → {dst}")


if __name__ == "__main__":
    main()
