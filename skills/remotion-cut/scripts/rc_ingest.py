#!/usr/bin/env python3
"""把一条视频接入 Remotion 工程：统一母版、转写逐字时间、生成可编辑断句稿和气口预览入口。

用法: rc_ingest.py <视频> <Remotion 工程> [--start 秒 --end 秒] [--model small] [--threads 4]
产出: <工程>/_cut/{probe.json,master.mp4,tokens.json,script.raw.txt,script.txt,lines.tsv}、public/cut_source.mp4
"""
import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../tools"))  # noqa: E401,E702
try: import kit_python  # noqa: E701,F401  没进 .venv 时自动转过去，见 tools/kit_python.py
except ImportError: pass  # noqa: E701
import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILLS = HERE.parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from rc_common import glossary_shows, line_text, probe, split_lines, to_tokens, transcribe  # noqa: E402

FILLERS = {"呃", "嗯", "额"}


def run(*cmd):
    subprocess.run([str(c) for c in cmd], check=True)


def loudness(path):
    err = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-map", "0:a:0", "-af", "ebur128=framelog=quiet", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    found = re.findall(r"I:\s+(-?[\d.]+) LUFS", err)
    if not found:
        raise SystemExit("无法测量响度")
    return float(found[-1])


def make_master(video, cut, start, end, facts):
    master = cut / "master.mp4"
    begin = start or 0
    length = (end if end is not None else facts["duration"]) - begin
    if facts["hdr"]:
        trim = [begin, length] if start is not None or end is not None else []
        if os.name == "nt" or not shutil.which("zsh"):
            run(sys.executable, HERE / "to_sdr.py", video, master, *trim)
        else:
            run("zsh", HERE / "to_sdr.sh", video, master, *trim)
    else:     # -ss 放 -i 前并重编码：帧精确，音画同起点（流复制会从关键帧起，音画错开）
        run("ffmpeg", "-v", "error", "-y", "-ss", begin, "-i", video, "-t", length, "-map", "0:v:0", "-map", "0:a:0", "-c:v", "libx264", "-preset", "medium", "-crf", "12",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "320k", "-movflags", "+faststart", master)
    return master


def make_proxy(master, project):
    gain = -13 - loudness(master)
    run("ffmpeg", "-v", "error", "-y", "-i", master, "-map", "0:v:0", "-an",
        "-vf", "scale=720:1280:force_original_aspect_ratio=increase,crop=720:1280,fps=30",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-g", "15", "-pix_fmt", "yuv420p", "-movflags", "+faststart", project / "public/cut_source.mp4")
    return gain


def skeleton(lines, shows=None):
    """shows：术语表给出的字幕写法 {分词下标: 显示文字}，写成 字{改字}，音频不动。"""
    rows = ["# 改这份断句稿后运行 rc_cut.py。[字]=删音频和字幕；字{改字}=只改字幕；字{}=藏字幕；行首 ~ =整行删；行尾 ，。？！控制停顿。"]
    previous = None
    index = 0
    shows = shows or {}
    for line in lines:
        cells = []
        for t in line:
            if t["t"] in FILLERS:
                cells.append(f"[{t['t']}]")
            elif index in shows:
                cells.append(f"{t['t']}{{{shows[index]}}}")
            else:
                cells.append(t["t"])
            index += 1
        punct = line[-1].get("punct") or "，"
        gap = "" if previous is None else f"  # 前停 {max(0, line[0]['s'] - previous):.2f}s"
        rows.append("|".join(cells) + punct + gap)
        previous = line[-1]["e"]
    return "\n".join(rows) + "\n"


def lines_tsv(lines, shows):
    """给人读的逐字稿。按分词套术语表的写法，错词被断到两行时也能改对。"""
    rows, index = [], 0
    for line in lines:
        shown = []
        for tok in line:
            text = shows.get(index, tok["t"])
            if text:
                shown.append({**tok, "t": text})
            index += 1
        rows.append(f"{line[0]['s']:.3f}\t{line[-1]['e']:.3f}\t{line_text(shown)}\n")
    return "".join(rows)


def install_preview(project):
    src = project / "src"
    shutil.copy2(HERE.parent / "assets/EdlPreview.tsx", src / "EdlPreview.tsx")
    data = src / "edl_preview.ts"
    if not data.exists():
        data.write_text('export const EDL = { fps: 30, frames: 30, audio: "cut_audio.wav", segs: [{ at: 0, from: 0, to: 30 }] };\nexport const EDL_SUBS: [number, number, string][] = [];\n', encoding="utf-8")
    root = src / "Root.tsx"
    text = root.read_text(encoding="utf-8")
    if "EdlPreview" in text:
        return
    if "<>" not in text or not re.search(r"^import .*$", text, re.M):
        raise SystemExit("Root.tsx 结构不识别，请手动加 A-气口预览 Composition")
    last = list(re.finditer(r"^import .*$", text, re.M))[-1]
    text = text[:last.end()] + '\nimport { EdlPreview } from "./EdlPreview";\nimport { EDL } from "./edl_preview";' + text[last.end():]
    text = text.replace("<>", '<>\n    <Composition id="A-气口预览" component={EdlPreview} durationInFrames={EDL.frames} fps={EDL.fps} width={1080} height={1920} defaultProps={{ showMarkers: true }} />', 1)
    root.write_text(text, encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video", type=Path)
    ap.add_argument("project", type=Path)
    ap.add_argument("--start", type=float)
    ap.add_argument("--end", type=float)
    ap.add_argument("--model", default="small")
    ap.add_argument("--language", default="zh")
    ap.add_argument("--threads", type=int, default=4)
    a = ap.parse_args()
    project = a.project.resolve()
    if not (project / "src/Root.tsx").exists():
        raise SystemExit("先用所选风格包的 new_project.sh 建 Remotion 工程")
    cut = project / "_cut"
    cut.mkdir(exist_ok=True)
    facts = probe(a.video.resolve())
    (cut / "probe.json").write_text(json.dumps(facts, ensure_ascii=False, indent=1), encoding="utf-8")
    master = make_master(a.video.resolve(), cut, a.start, a.end, facts)
    gain = make_proxy(master, project)
    tokens = to_tokens(transcribe(master, a.model, a.language, a.threads))
    lines = split_lines(tokens)
    (cut / "tokens.json").write_text(json.dumps(tokens, ensure_ascii=False), encoding="utf-8")
    shows = glossary_shows(tokens)
    raw_script = skeleton(lines, shows)
    (cut / "script.raw.txt").write_text(raw_script, encoding="utf-8")
    (cut / "script.txt").write_text(raw_script, encoding="utf-8")
    # lines.tsv 是给人读的逐字稿：术语表里的错词直接显示成正词，和断句稿的 字{改字} 一致
    (cut / "lines.tsv").write_text(lines_tsv(lines, shows), encoding="utf-8")
    if shows:
        fixed = sorted({f"{tokens[i]['s']:.2f}s" for i in shows})
        print(f"术语表改了 {len(fixed)} 处字幕写法（{'、'.join(fixed[:8])}），音频没动；校对时逐处确认并登记到 _gate/proofread.md")
    install_preview(project)
    print(f"✅ {len(tokens)} 个词，{len(lines)} 行；代理响度补偿 {gain:+.1f} dB；下一步改 {cut / 'script.txt'}，再跑 rc_cut.py")


if __name__ == "__main__":
    main()
