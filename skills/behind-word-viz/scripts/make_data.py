#!/usr/bin/env python3
"""生成 src/data.ts：每条 <ID>_SUBS = [起, 止, 中文, 英文] + <ID>_DUR。
英文在 _work/en/<id>.txt，一行对一条字幕（行数必须相等），写成「中文字幕 | English」：中文和当前字幕不一致就报错，防止中文改了英文没跟着改。
只写英文的旧写法仍然接受（剪映路线），但默认路线的闸门要求带中文。自动去标点（留单词里的撇号、连字符、AI+IP 的加号），没有英文文件就只出中文。
用法: make_data.py <工程>"""
import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../tools"))  # noqa: E401,E702
try: import kit_python  # noqa: E701,F401  没进 .venv 时自动转过去，见 tools/kit_python.py
except ImportError: pass  # noqa: E701
import glob, json, re, sys
from pathlib import Path
P = Path(sys.argv[1])
out = ["// 由 scripts/make_data.py 生成：时间线字幕（秒），第 4 项是英文（无标点）"]
for f in sorted(glob.glob(str(P / "_work/*_subs.json"))):
    n = Path(f).name.split("_")[0]
    subs = json.load(open(f)); dur = json.load(open(P / f"_work/{n}_segs.json"))["duration"]
    ef = P / f"_work/en/{n}.txt"
    en = ef.read_text().strip().split("\n") if ef.exists() else [""] * len(subs)
    if len(en) != len(subs):
        sys.exit(f"{n}: 英文 {len(en)} 行 ≠ 字幕 {len(subs)} 条")
    pairs = [re.match(r"^(.*?)\s*(?:\t|\|)\s*(.*)$", l) for l in en]
    if ef.exists() and any(pairs):
        stale = [f"  第 {i} 行：英文对的是「{m.group(1).strip() if m else ''}」，当前字幕是「{s[2]}」" for i, (m, s) in enumerate(zip(pairs, subs), 1) if not m or m.group(1).strip() != s[2]]
        if stale:
            sys.exit(f"{n}: 中文改过，这些行的英文要重翻（每行写成：当前中文字幕 | English）\n" + "\n".join(stale))
        en = [m.group(2) for m in pairs]
    clean = []
    for l in en:
        l = re.sub(r"(?<=\d),(?=\d{3})", "", l)
        l = re.sub(r'[,.?!:;"“”…，。？！：；]', "", l)
        l = re.sub(r"(^|\s)'|'(\s|$)", r"\1\2", l)
        clean.append(re.sub(r"\s+", " ", l).strip())
    out.append(f"export const {n.upper()}_SUBS: [number, number, string, string][] = {json.dumps([[round(s[0], 3), round(s[1], 3), s[2], e] for s, e in zip(subs, clean)], ensure_ascii=False)};")
    out.append(f"export const {n.upper()}_DUR = {dur};")
    print(n, len(subs), "条", "（无英文）" if not ef.exists() else "")
(P / "src/data.ts").write_text("\n".join(out) + "\n")
