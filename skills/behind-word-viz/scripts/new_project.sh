#!/bin/zsh
# 用法: new_project.sh <工程目录>
# 建 Remotion 竖屏工程（人后大字风）：拷模板、克隆 node_modules（APFS cp -c 不占空间）、独立 git init。
# 之后按 SKILL.md「流程」放口播：from_jianying.py + rebuild_aroll.py，或 from_srt.py。
set -e
SK="${0:A:h}/.."
P="${1:?工程目录}"
[ -e "$P" ] && { echo "✗ $P 已存在"; exit 1; }
mkdir -p "$P"; cp -R "$SK/assets/template/." "$P/"
mkdir -p "$P/public/sfx" "$P/public/fonts"; cp "$SK"/assets/sfx/*.wav "$P/public/sfx/"; cp "$SK/assets/fonts/Cherolina.otf" "$P/public/fonts/"
# 渲染助手开着时（tools/render_helper.py）先从它的依赖仓克隆，不用联网；沙箱里渲染前还要跑一次 render_request.py install
STORE=$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1])).get("store_path") or "")' "${SK:A:h:h}/.render-helper/heartbeat.json" 2>/dev/null)
NM=$(ls -d ./projects/*/node_modules/@remotion/media 2>/dev/null | head -1)
if [ -n "$STORE" ] && [ -d "$STORE/node_modules/@remotion/media" ]; then cp -c -R "$STORE/node_modules" "$P/node_modules"
elif [ -n "$NM" ]; then cp -c -R "${NM%/@remotion/media}" "$P/node_modules"; else (cd "$P" && npm i --no-audit --no-fund); fi
# 占位口播（灰底静音 40s）：让模板开箱就能在 Studio 里预览；放真口播时会被覆盖
ffmpeg -v error -y -f lavfi -i color=c=0x3a3f4a:s=720x1280:r=30 -f lavfi -i anullsrc=r=48000:cl=stereo -t 40 -c:v libx264 -preset veryfast -c:a aac "$P/public/aroll_c1.mp4"
zsh "$SK/scripts/subset_font.sh" "$P" >/dev/null
cd "$P" && git init -q && echo "✅ $P（git 顶层: $(git rev-parse --show-toplevel)）"
