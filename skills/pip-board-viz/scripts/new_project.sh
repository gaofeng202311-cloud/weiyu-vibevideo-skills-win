#!/bin/zsh
# 用法:
#   new_project.sh <工程目录> --input <输入目录> [--title "第一行|第二行|english"]   已有成品口播时
#   new_project.sh <工程目录> --cut-first [--title "..."]                          走 remotion-cut：先建工程，再转写和气口
#   new_project.sh <工程目录> --adopt                                              rc_finalize --target pip 之后接上口播
# 输入目录必须有 public/aroll.mp4、_work/tokens.txt、_work/subtitles.json（格式见 check_input.py）。
set -e
P="$1"; shift || true
INPUT=""; TITLE=""; MODE="input"
while (( $# )); do
  case "$1" in
    --input) INPUT="$2"; shift 2 ;;
    --title) TITLE="$2"; shift 2 ;;
    --cut-first) MODE="cut"; shift ;;
    --adopt) MODE="adopt"; shift ;;
    *) echo "未知参数: $1"; exit 1 ;;
  esac
done
[[ -n "$P" ]] || { echo "用法见脚本开头"; exit 1; }
[[ "$MODE" != "input" || -d "$INPUT" ]] || { echo "用法见脚本开头"; exit 1; }
SK="${0:A:h:h}"
KIT="${SK:h:h}"
[[ -n "$RENDER_HELPER" || ! -x "$KIT/.venv/bin/python3" ]] || PATH="$KIT/.venv/bin:$PATH"   # 用 setup.sh 建的 .venv，不用手动激活

write_title() {
  [[ -n "$TITLE" ]] || return 0
  python3 - "$TITLE" "$P/src/title.json" <<'PY'
import json, sys
parts = (sys.argv[1].split("|") + ["", "", ""])[:3]
json.dump({"l1": parts[0], "l2": parts[1], "en": parts[2].lower()}, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False)
PY
}

# 接上口播：同步片长、人脸跟踪、字体子集
attach() {
  python3 "$SK/scripts/check_input.py" "$P"
  local FR=$(ffprobe -v error -count_packets -select_streams v:0 -show_entries stream=nb_read_packets -of csv=p=0 "$P/public/aroll.mp4")
  FR="${FR%%,*}"
  sed -i '' "s/DURATION_FRAMES = [0-9]*/DURATION_FRAMES = $FR/" "$P/src/config.ts"
  echo "片长 $FR 帧"
  python3 "$SK/scripts/face_track.py" "$P/public/aroll.mp4" "$P/src/faceTrack.json"
  (cd "$P" && zsh ./scripts_subset.sh >/dev/null) && echo "字体已子集化"
}

if [[ "$MODE" == "adopt" ]]; then
  [[ -f "$P/src/pipkit.tsx" ]] || { echo "不是圆窗工程: $P"; exit 1; }
  P="${P:A}"
  write_title
  attach
  echo "✓ 口播已接入。预览: cd \"$P\" && npx remotion studio --port 3137"
  exit 0
fi

if [[ "$MODE" == "input" ]]; then
  INPUT="${INPUT:A}"
  python3 "$SK/scripts/check_input.py" "$INPUT"
fi
[[ -e "$P" ]] && { echo "目标已存在: $P"; exit 1; }
mkdir -p "${P:h}"; P="${P:A}"
cp -R "$SK/assets/template" "$P"
mkdir -p "$P/public/sfx" "$P/public/img" "$P/public/fonts" "$P/_work" "$P/out"
print -r -- "$SK/assets" > "$P/.pack_assets"
cp "$SK/assets/fonts/Cherolina.otf" "$P/public/fonts/Cherolina.otf"
# 已有同版本依赖就用 APFS 克隆，不重复占盘
WANT=$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["dependencies"]["remotion"])' "$P/package.json")
SEED=""
for d in "$KIT"/projects/*/node_modules(N/); do
  [[ -f "$d/remotion/package.json" ]] || continue
  [[ "$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["version"])' "$d/remotion/package.json")" == "$WANT" ]] && { SEED="$d"; break; }
done
# 渲染助手开着时（tools/render_helper.py）先从它的依赖仓克隆，不用联网；沙箱里渲染前还要跑一次 render_request.py install
STORE=$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1])).get("store_path") or "")' "$KIT/.render-helper/heartbeat.json" 2>/dev/null || true)
if [[ -n "$STORE" && -d "$STORE/node_modules/@remotion/media" ]] && cp -c -R "$STORE/node_modules" "$P/node_modules" 2>/dev/null; then echo "依赖已从渲染助手的依赖仓克隆"
elif [[ -n "$SEED" ]] && cp -c -R "$SEED" "$P/node_modules" 2>/dev/null; then echo "依赖已从 ${SEED:h:t} 克隆"; else (cd "$P" && npm i --silent --no-audit --no-fund); fi
python3 "$KIT/tools/gate.py" style "$P" pip-board
"$SK/scripts/prep_sfx.sh" "$P"
write_title
if [[ "$MODE" == "input" ]]; then
  cp "$INPUT/public/aroll.mp4" "$P/public/aroll.mp4"
  cp "$INPUT/_work/tokens.txt" "$P/_work/tokens.txt"
  cp "$INPUT/_work/subtitles.json" "$P/_work/subtitles.json"
  attach
else
  (cd "$P" && zsh ./scripts_subset.sh >/dev/null) && echo "字体已子集化"
fi
(cd "$P" && git init -q -b main && [[ "$(git rev-parse --show-toplevel)" == "$(pwd -P)" ]] && echo "git 仓库: $P")
if [[ "$MODE" == "cut" ]]; then
  echo "✓ 工程就绪。下一步 rc_ingest.py <视频> \"$P\"；rc_finalize.py \"$P\" c1 --target pip 之后运行 new_project.sh \"$P\" --adopt"
else
  echo "✓ 工程就绪。预览: cd \"$P\" && npx remotion studio --port 3137"
fi
