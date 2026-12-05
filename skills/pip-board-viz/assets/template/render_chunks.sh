#!/bin/zsh
# 分段渲染(可续跑):每段 1800 帧,画面静音渲,最后拼接 + 接 Remotion 混音(人声+音效)
# 改了画面或音效后要重渲:先删 out/chunks 和 out/mix.wav
# 成片必须是 BT.709(闸门 export 会查):分段渲染带 --color-space=bt709,封装时再写一次色彩标签
# 并发:16GB 内存用 6(8 会爆),64GB 可设 CONCURRENCY=12 ./render_chunks.sh
cd "$(dirname "$0")"
TOTAL=$(grep -o "DURATION_FRAMES = [0-9]*" src/config.ts | grep -o "[0-9]*$"); STEP=1800; mkdir -p out/chunks
rm -f out/chunks/list.tmp
i=0
for ((s=0; s<TOTAL; s+=STEP)); do
  e=$(( s+STEP-1 < TOTAL-1 ? s+STEP-1 : TOTAL-1 ))
  f=$(printf "out/chunks/c%02d.mp4" $i)
  if [[ ! -s $f ]]; then
    echo "== chunk $i frames $s-$e"
    npx remotion render Main "$f.tmp.mp4" --frames=$s-$e --concurrency=${CONCURRENCY:-6} --crf=18 --muted --codec=h264 --color-space=bt709 || exit 1
    mv "$f.tmp.mp4" "$f"
  fi
  echo "file '$(basename $f)'" >> out/chunks/list.tmp
  i=$((i+1))
done
mv out/chunks/list.tmp out/chunks/list.txt
ffmpeg -v error -y -f concat -safe 0 -i out/chunks/list.txt -c copy out/chunks/video.mp4 || exit 1
# 音轨:Remotion 单独导出「人声 + 音效」混音,再过 -1dB 限幅
[[ -s out/mix.wav ]] || npx remotion render Main out/mix.wav --codec=wav --concurrency=1 || exit 1
ffmpeg -v error -y -i out/chunks/video.mp4 -i out/mix.wav -map 0:v -map 1:a -c:v copy -colorspace bt709 -color_primaries bt709 -color_trc bt709 -af "alimiter=limit=0.89:attack=2:release=50:level=disabled" -c:a aac -b:a 256k -shortest -movflags +faststart "out/成片.mp4" || exit 1
echo "DONE"
