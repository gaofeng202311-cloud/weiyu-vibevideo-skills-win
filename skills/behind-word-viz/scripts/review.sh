#!/bin/zsh
# 审查联系表：每秒抽一帧（只裁上半屏+头，0–1333 行），9×4 一张，存 out/seq/sheet_<id>_N.jpg。逐张看：
#   字大小 / 元素碰撞 / 黑透压字 / 出画 / 背后大字被挡 / 停留太短 / 上方字太多 / 黄色和划线有没有混进来
# 用法: review.sh <工程> "C1-片名:c1" ["C2-片名:c2" ...]
[[ -n "$RENDER_HELPER" || ! -x "${0:A:h:h:h:h}/.venv/bin/python3" ]] || PATH="${0:A:h:h:h:h}/.venv/bin:$PATH"   # 用 setup.sh 建的 .venv，不用手动激活
P="${1:?工程}"; shift; cd "$P" || exit 1
rm -rf out/bundle; npx remotion bundle src/index.ts --out-dir out/bundle >/dev/null 2>&1 || exit 1
for spec in "$@"; do
  id=${spec%%:*}; n=${spec##*:}
  rm -rf out/seq/$n; mkdir -p out/seq/$n
  npx remotion render out/bundle "$id" out/seq/$n --sequence --every-nth-frame=30 --image-format=jpeg --scale=0.3 --concurrency=6 --log=error >/dev/null 2>&1
  # 偶发一帧都没出（首次打包撞上别的进程）：重试一次并把报错打出来
  [ -z "$(ls out/seq/$n 2>/dev/null)" ] && npx remotion render out/bundle "$id" out/seq/$n --sequence --every-nth-frame=30 --image-format=jpeg --scale=0.3 --concurrency=4 2>&1 | tail -5
  python3 - "$n" <<'PY'
import sys, glob, re
from PIL import Image, ImageDraw
n = sys.argv[1]
fs = sorted(glob.glob(f"out/seq/{n}/*.jpeg"), key=lambda f: int(re.findall(r"(\d+)", f.split("/")[-1])[-1]))
W, H = 324, 400
for part in range(0, len(fs), 36):
    ch = fs[part:part + 36]
    o = Image.new("RGB", (W * 9, H * 4), "black"); d = ImageDraw.Draw(o)
    for i, f in enumerate(ch):
        o.paste(Image.open(f).crop((0, 0, W, H)), ((i % 9) * W, (i // 9) * H)); d.text(((i % 9) * W + 6, (i // 9) * H + 4), f"{part + i}s", fill=(255, 255, 0))
    o.save(f"out/seq/sheet_{n}_{part // 36}.jpg", quality=80)
print(n, len(fs), "帧 →", f"out/seq/sheet_{n}_*.jpg")
PY
done
rm -rf out/bundle
