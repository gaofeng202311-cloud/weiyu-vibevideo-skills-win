#!/bin/zsh
# 导出成片（画面 + 人声 + 音效 + BGM），本机渲染后拷到目标目录。用户说「导出」才跑（平时只开 Studio 预览）。
# 用法: export.sh <工程> <输出目录> "C1-片名:文件名" ["C2-片名:文件名" ...]
# 画质（2026-11-16 用户：「我要的就是最高清的导出」）：口播必须原生分辨率（不是 720 代理），crf 16 + jpeg 100 + 音频 320k；导出后列三方分辨率码率。
# 1080 抠像层（VP9 alpha）解码重：并发 6 会 Could not extract frame / Timeout（11-16），默认并发 3、超时 120s，可用 CONC= TIMEOUT= 覆盖。
# jpeg 100 + 1080 整片会写满系统盘（11-16 ENOSPC，空闲 13G 不够）：默认 95，肉眼无差；开渲前 df 看系统盘 ≥15G。
# 渲染 TMPDIR 别放 exFAT 外置盘；中途 Target closed 这类报错，渲完用 ffmpeg -f null 整条解码复核。
SK="${0:A:h}"
P="${1:?工程}"; DST="${2:?输出目录}"; shift 2; DST="${DST:A}"; cd "$P" || exit 1
mkdir -p "$DST" out/final
rm -rf out/bundle; npx remotion bundle src/index.ts --out-dir out/bundle >/dev/null 2>&1 || exit 1
for spec in "$@"; do
  id=${spec%%:*}; name=${spec##*:}
  echo "== $name $(date +%H:%M:%S)"
  npx remotion render out/bundle "$id" "out/final/$name.mp4" --codec=h264 --color-space=bt709 --crf=16 --jpeg-quality=${JPGQ:-95} --offthreadvideo-cache-size-in-bytes=2000000000 --audio-codec=aac --audio-bitrate=320k --concurrency=${CONC:-3} --timeout=${TIMEOUT:-120000} --log=error || { echo "FAIL $name"; continue; }
  cid=$(printf "%s" "${id%%-*}" | tr "A-Z" "a-z")
  python3 "$SK/fix_av_sync.py" "out/final/$name.mp4" "public/aroll_$cid.mp4" || { echo "FAIL sync $name"; continue; }
  cp "out/final/$name.mp4" "$DST/$name.mp4" && rm "out/final/$name.mp4" && echo "-- done $name $(date +%H:%M:%S)"
done
rm -rf out/bundle; echo ALLDONE
