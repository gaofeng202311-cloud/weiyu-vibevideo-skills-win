#!/usr/bin/env python3
"""阶段闸门：每个阶段用脚本核对真实证据，通过后写 _gate/<stage>.json。

用法:
  python3 tools/gate.py style <工程> behind-word|pip-board                     # 声明包装风格；圆窗工程的 new_project.sh 已自动声明
  python3 tools/gate.py receipt <工程> plan|cut|package [--case <案例目录名>]   # 出阅读抽查，package 必须选案例
  python3 tools/gate.py <工程> plan|cut|preview|package
  python3 tools/gate.py round <工程> begin [--final]                          # 开一轮审片，生成带视觉码的联系表
  python3 tools/gate.py round <工程> commit                                   # 提交这一轮的缺陷记录
  python3 tools/gate.py <工程> export --mp4 <成片.mp4>                         # 多条用 --mp4 c1=a.mp4 --mp4 c2=b.mp4
  python3 tools/gate.py report <工程>                                         # 生成唯一允许的完工汇报

退出码: 0 全部通过；1 有检查失败；2 用法错误。
本文件只用标准库 + ffmpeg/ffprobe。字体和音画偏移分别调用工具包已有依赖 fontTools、fix_av_sync.measure。
不要为了通过而修改本文件、_gate/*.json 或任何证据。

节奏阈值的标定（2026-11-21，5 个 cases 用占位口播渲染包装层，2fps、取 y110–740、跳过开头标题 7.5s）：
  案例        有包装占比  最长静止   亮像素≥50% 的帧占比
  01 创业      0.682      7.0s      0.070
  02 不选      0.639      7.0s      0.031
  03 痛苦      0.679      18.0s     0.089
  04 专注      0.638      18.0s     0.000
  05 面试      0.670      12.5s     0.105
  取值：有包装 ≥0.50；过满帧占比 ≤0.15；帧差 <0.10 算静止。
  静止时长不再是硬门槛（负责人 2026-11-22：看情况）。软阈值 BEHIND_STATIC_SOFT = 8s：案例 01、02 实测 7.0s 在阈值内，
  03、04、05（12.5–18s）超过。超过的每一段要在 review.md 的「## 静止段」写明这个时间段为什么该停住，闸门只报警告。
相似度标定：5 个案例两两 5-gram Jaccard 最高 0.133，被包含率最高 0.407（模板与样片对案例）。取 Jaccard ≥0.30 或被包含率 ≥0.60 判近似抄袭。

风格：plan 通过时把风格写进戳记并封印，之后各阶段只认戳记。改声明文件会让 plan 失效，整条链重过。

圆窗关系图节奏标定（2026-11-22，cases/pip-board 5 个案例，口播换纯色占位，2fps，取 y660–1400，跳过开头 7.5s）：
  案例        版式   最长静止   亮像素≥1% 的帧占比   亮像素≥50% 的帧占比
  01 顺风局   圆窗   6.0s      0.608               0.000
  02 挣钱     圆窗   5.5s      0.376               0.000
  03 不接广告 圆窗   3.0s      0.535               0.000
  04 百度     演讲   31.5s     0.403               0.000
  05 FDE      演讲   11.0s     0.435               0.000
  取值：帧差 <0.25 算静止（颗粒噪声 p10 为 0.07–0.09）；有包装 ≥0.30；过满 ≤0.10。
  静止软阈值：圆窗版 PIP_STATIC_SOFT_BOARD = 7s（三个圆窗案例最长 6.0s），演讲版 PIP_STATIC_SOFT_SPEECH = 12s（案例 05 为 11.0s，案例 04 的 31.5s 要写理由）。
  超过软阈值不判失败，但每一段都要在 review.md 的「## 静止段」写理由。
  单段圆窗上限 19s（案例最长 18.8s）。两两 5-gram Jaccard 最高 0.095、被包含率最高 0.384，沿用同一相似度阈值。
"""
try: import kit_python  # noqa: E701,F401  没进 .venv 时自动转过去，见 tools/kit_python.py
except ImportError: pass  # noqa: E701
import argparse
import hashlib
import json
import math
import os
import re
import secrets
import shutil
import subprocess
import sys
from collections import Counter
from difflib import SequenceMatcher
from datetime import datetime, timezone
from pathlib import Path

STAGES = ["plan", "cut", "preview", "package", "export"]
ROOT = Path(__file__).resolve().parents[1]
GATE_FILE = Path(__file__).resolve()
AV_SYNC = ROOT / "skills/behind-word-viz/scripts/fix_av_sync.py"
TEMPLATE_C1 = ROOT / "skills/behind-word-viz/assets/template/src/C1.tsx"

FPS = 30
SAMPLES_PER_FRAME = 1600
LUFS_MIN, LUFS_MAX = -14.0, -12.0
PEAK_MAX = -0.1
QA_TEXT_RATIO_MIN = 0.90
QA_LUFS_TOLERANCE = 0.5
AV_OFFSET_MAX = 0.010
MAX_SUB_WIDTH = 11
BEHIND_MIN, BEHIND_MAX = 3, 7
COVER_MAX = 4
FIRST_LINE_MIN = 4
OPENING_MATCH_CHARS = 6
SHEET_W, SHEET_H = 2916, 1600
SHEET_FRAMES = 36
SHEET_MIN_CONTRAST = 30
REVIEW_MIN_CHARS = 10
RECEIPT_LINES = 3
RECEIPT_MIN_RATIO = 0.85
RECEIPT_MIN_CHARS = 8
RECEIPT_DOCS = {
    "plan": ["skills/hook-opening/SKILL.md", "skills/hook-opening/references/hook-patterns.md",
             "skills/live-clip/references/selection.md", "skills/live-clip/references/publish-pack.md"],
    "cut": ["skills/live-clip/references/editing-rules.md"],
    "package": ["skills/behind-word-viz/SKILL.md", "skills/behind-word-viz/references/style-rules.md",
                "skills/behind-word-viz/references/user-prefs.md", "skills/behind-word-viz/references/components.md"],
}
MIN_ANGLES = 5
AUDIENCE_ACTIONS = ("停留", "看下去", "点赞", "评论", "关注")
PAYOFF_MAX = 15.0
BEAT_SECONDS = 15
BEAT_MIN = 3
VISUAL_REPEAT_RATIO = 0.6
ANSWER_MIN_CHARS = 6
TITLE_SECONDS = 7.5
RHYTHM_FPS = 2
RHYTHM_W, RHYTHM_H = 64, 36
INK_LEVEL = 40
PRESENT_INK = 0.01
PRESENT_MIN = 0.50
CROWD_INK = 0.50
CROWD_MAX = 0.15
STATIC_DIFF = 0.10
BEHIND_STATIC_SOFT = 8.0
HOLD_RANGE_TOLERANCE = 0.5
HOLD_REASON_MIN = 12
HOLD_QUOTE_MIN = 4
HOLD_OWN_MIN = 6
SIM_JACCARD = 0.30
SIM_CONTAIN = 0.60
SHINGLE = 5
MIN_ROUNDS = 2
BEHIND_STYLE, PIP_STYLE = "behind-word", "pip-board"
STYLES = (BEHIND_STYLE, PIP_STYLE)
STYLE_FILE = "_gate/style.json"
PIP_PACK = ROOT / "skills/pip-board-viz"
PIP_CASES = ROOT / "cases/pip-board"
PIP_TEMPLATE = PIP_PACK / "assets/template"
PIP_CHECK_INPUT = PIP_PACK / "scripts/check_input.py"
PIP_FONT_CHECK = PIP_PACK / "scripts/font_check.py"
PIP_RECEIPT_DOCS = ["skills/pip-board-viz/SKILL.md", "skills/pip-board-viz/references/style-rules.md", "skills/pip-board-viz/references/user-prefs.md",
                    "skills/pip-board-viz/references/components.md", "skills/pip-board-viz/references/motifs.md"]
PIP_MODES = {"FULL", "PIP", "BACK"}
PIP_FACE_MIN = 2 / 3
PIP_RUN_MAX = 19.0
PIP_TP_MAX = -1.0
PIP_QA_STEP = 2.0
PIP_SHEET_CELLS = 12
PIP_SHEET_W, PIP_SHEET_H = 2592, 1536
PIP_RELATION_TAGS = {"Card", "Edge", "Cam", "Net", "Chain", "Icons", "FullImage"}
PIP_SPEECH_TAGS = {"LowShade", "Bubbles", "Chips", "Chain", "Checklist", "Icons", "Steps", "Big", "FullImage", "KeyLine"}
PIP_SPEECH_MIN_TAGS = 3
PIP_RHYTHM_DIFF = 0.25
PIP_INK_LEVEL = 120
PIP_STATIC_SOFT_BOARD = 7.0
PIP_STATIC_SOFT_SPEECH = 12.0
PIP_PRESENT_MIN = 0.30
PIP_CROWD_MAX = 0.10
COMPARE_LABELS = ("版式", "字号", "密度", "动效", "画质", "字幕安全")
SCAFFOLD = {"Clip", "Appear", "Sfx", "AbsoluteFill", "Sequence", "Audio", "Bgm", "Scrim", "ARoll", "Shade", "Behind",
            "PersonFront", "Subtitles", "Title", "Img", "Video", "OffthreadVideo", "React"}
GENERIC = {"Pill", "Card", "Ticker", "Bubble", "Stamp", "FallAway", "People", "Count"}
DIGITS = ["01110 10001 10011 10101 11001 10001 01110", "00100 01100 00100 00100 00100 00100 01110",
          "01110 10001 00001 00110 01000 10000 11111", "11110 00001 00001 01110 00001 00001 11110",
          "00010 00110 01010 10010 11111 00010 00010", "11111 10000 11110 00001 00001 10001 01110",
          "00110 01000 10000 11110 10001 10001 01110", "11111 00001 00010 00100 01000 01000 01000",
          "01110 10001 10001 01110 10001 10001 01110", "01110 10001 10001 01111 00001 00010 01100"]
NO_LINE_START = set("的了着地得")
NUMERALS = set("零一二两三四五六七八九十百千万亿")
SENT = set("。？！?!")
COMMA = set("，,、；;：:")
GLOSSARY = ROOT / "skills/remotion-cut/glossary.tsv"
PROOF_WINDOW = 2.0
PROOF_SKIP_FINAL = {"删除", "藏字幕"}
HOLD_GENERIC = re.compile(r"节奏|需要|合适|没问题|没有问题|故意|特意|留白|保持|停留|停住|静止|不动|画面|这里|这段|这一段|此处|可以|应该|正确|就是|因为|所以|好看|稳定|合理|效果|更好|观众|符合|风格|设计|如此|这样|时间|比较|觉得|认为|我们|本片")

PLACEHOLDER = re.compile(r"TODO|FIXME|TBD|待补|待填|占位|示例|x{3,}|lorem", re.I)
EN_PUNCT = re.compile(r'[,.?!:;"“”…，。？！：；]')
THIRD_PERSON = re.compile(r"(用户|使用者|user).{0,6}(已|确认|同意|confirmed|approved)", re.I)
NEGATIVE = re.compile(r"不行|不对|不确认|不通过|不可以|先别|别导|重剪|再改|还要改")
FULL_AUTO_WORD = re.compile(r"全自动|full[ -]?auto", re.I)
STOCK = re.compile(r"你知道吗|你敢信|\d+\s*%\s*的人|今天教大家|今天给大家|一定要看到最后|建议收藏|大家好|不会还有人|震惊|绝了|炸裂|在这个.{0,12}的时代|让我们一起|不得不说")
COPY_BANNED = re.compile(r"首先|其次|赋能|不仅.{0,12}更|成立|掂量|你有没有过这种感觉")
TEMPLATE_LEFTOVERS = ("第一行标题", "第二行标题", "示例分镜", "示例时间点", "先想事", "再找人", "一次只出一个")
PLAN_FORMAT = (
    "plan.md 需要这些二级标题：## 内容地图 / ## 切片表（表头含 时间段、时长、核心观点）/ ## 开头（2–3 个 ### 小节，"
    "每节写 第一句：「原话」、兑现句：「原话」、兑现秒：数字、筛1–筛4：是，证据、筛5：否，证据）/ ## 候选角度（表头 角度、结论、理由；≥5 行，一行选用）/ "
    "## 观众动作（表头 动作、回答、原话；停留 看下去 点赞 评论 关注）/ ## 标题 / ## 封面字 / ## 正文 / ## 标签 / ## 发布时间 / ## 待确认的词 / ## 风险表（表格）"
)


def norm(text):
    return re.sub(r"[^\w]|_", "", text).lower()


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def mtime(path):
    return path.stat().st_mtime_ns


def run(cmd, timeout=1800, cwd=None):
    try:
        return subprocess.run([str(c) for c in cmd], capture_output=True, text=True, errors="replace", timeout=timeout, cwd=cwd)
    except (OSError, subprocess.TimeoutExpired) as e:
        return subprocess.CompletedProcess(cmd, 127, "", str(e))


def _node_bin(base, name):
    bin_dir = Path(base) / "node_modules/.bin"
    if os.name == "nt":
        cmd = bin_dir / f"{name}.cmd"
        if cmd.exists():
            return cmd
    return bin_dir / name


def _link_dir(dst, src):
    dst, src = Path(dst), Path(src).resolve()
    if os.name == "nt":
        r = subprocess.run(["cmd", "/c", "mklink", "/J", str(dst), str(src)], capture_output=True, text=True)
        if r.returncode == 0:
            return
        shutil.copytree(src, dst)
    else:
        dst.symlink_to(src)


def _unlink_dir(dst):
    dst = Path(dst)
    if os.name == "nt" and dst.exists():
        try:
            os.rmdir(dst)  # removes NTFS junction without touching target
            return
        except OSError:
            pass
    if dst.is_symlink():
        dst.unlink()


def _jpeg_seq_raw(folder, vf):
    names = sorted(Path(folder).glob("*.jpeg"))
    if not names:
        return b""
    payload = b"".join(p.read_bytes() for p in names)
    return subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "image2pipe", "-framerate", str(RHYTHM_FPS), "-vcodec", "mjpeg", "-i", "-",
         "-vf", vf, "-f", "rawvideo", "-"],
        input=payload, capture_output=True,
    ).stdout


def _run_remotion_seq(cwd, remotion_bin, comp, out_dir, nth, scale, props_json=None, public_dir=None, timeout=3600):
    seq_win = ROOT / "tools/remotion_seq_win.mjs"
    if os.name == "nt" and seq_win.is_file() and (Path(cwd) / "node_modules/@remotion/renderer").is_dir():
        cmd = ["node", seq_win, "--entry", "src/index.ts", "--comp", comp, "--out", out_dir,
               "--nth", str(nth), "--scale", str(scale)]
        if props_json:
            cmd += ["--props-json", props_json]
        if public_dir:
            cmd += ["--public-dir", public_dir]
        return run(cmd, timeout, cwd=cwd)
    cmd = [remotion_bin, "render", "src/index.ts", comp, out_dir, "--sequence", f"--every-nth-frame={nth}",
           "--image-format=jpeg", f"--scale={scale}", "--muted", "--concurrency=4"]
    if props_json:
        cmd.append(f"--props={props_json}")
    if public_dir:
        cmd.append(f"--public-dir={public_dir}")
    cmd.append("--log=error")
    return run(cmd, timeout, cwd=cwd)


def seal_of(stamp):
    body = {k: stamp.get(k) for k in ("stage", "gate_sha256", "prev", "files", "style")}
    return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


class Gate:
    def __init__(self, project, stage):
        self.project = project
        self.stage = stage
        self.dir = project / "_gate"
        self.failed = 0
        self.files = set()
        self.failures = []
        self.warnings = []
        self.style = BEHIND_STYLE
        self.cmd = f"python3 tools/gate.py {project} {stage}"

    def warn(self, label):
        print(f"⚠️ {label}")
        self.warnings.append(label)

    def check(self, ok, label, fix=""):
        ok = bool(ok)
        print(f"✅ {label}" if ok else f"❌ {label}")
        if not ok:
            self.failed += 1
            self.failures.append(label)
            if fix:
                print(f"   修复：{fix}")
        return ok

    def path(self, rel):
        return self.project / rel

    def need(self, rel, fix, track=True):
        p = self.path(rel)
        ok = self.check(p.is_file() and p.stat().st_size > 0, f"文件存在且非空：{rel}", fix)
        if ok and track:
            self.files.add(rel)
        return p if ok else None

    def load_json(self, rel, fix, track=True):
        p = self.need(rel, fix, track)
        if not p:
            return None
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except (ValueError, UnicodeDecodeError) as e:
            self.check(False, f"JSON 可解析：{rel}（{e}）", fix)
            return None

    def newer(self, a, b, fix):
        pa, pb = self.path(a), self.path(b)
        if not (pa.exists() and pb.exists()):
            return self.check(False, f"{a} 比 {b} 新", fix)
        return self.check(mtime(pa) > mtime(pb), f"{a} 比 {b} 新", fix)


def declared_style(project):
    """读 _gate/style.json：没声明返回 None，内容不对返回 "invalid"。"""
    path = project / STYLE_FILE
    if not path.is_file():
        return None
    try:
        value = json.loads(path.read_text(encoding="utf-8")).get("style")
    except (ValueError, UnicodeDecodeError, AttributeError):
        return "invalid"
    return value if value in STYLES else "invalid"


def sealed_style(project):
    """plan 戳记里封印的风格；没有有效 plan 戳记时返回 None。"""
    path = project / "_gate/plan.json"
    try:
        stamp = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        return None
    if not isinstance(stamp, dict) or stamp.get("seal") != seal_of(stamp):
        return None
    return stamp.get("style") if stamp.get("style") in STYLES else None


def project_style(project):
    declared = declared_style(project)
    return sealed_style(project) or (declared if declared in STYLES else BEHIND_STYLE)


def check_style(g):
    """plan 阶段定风格：声明必须和工程模板对得上，未声明的只能是人后大字工程。"""
    declared = declared_style(g.project)
    is_pip = g.path("src/pipkit.tsx").is_file()
    fix = f"运行 python3 tools/gate.py style {g.project} pip-board（或 behind-word），声明后重过 plan"
    if declared == "invalid":
        g.check(False, f"{STYLE_FILE} 内容有效", fix)
        return
    if declared is None:
        g.check(not is_pip, "圆窗工程已声明风格", fix)
        g.style = BEHIND_STYLE
        return
    g.files.add(STYLE_FILE)
    g.style = declared
    g.check((declared == PIP_STYLE) == is_pip, f"风格声明 {declared} 与工程模板一致", fix)


def cmd_style(project, style):
    before = declared_style(project)
    (project / "_gate").mkdir(exist_ok=True)
    (project / STYLE_FILE).write_text(json.dumps({"style": style}, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"✅ 包装风格：{style}")
    if before != style and (project / "_gate/plan.json").is_file():
        print(f"⚠️ 风格变了，plan 戳记作废，要从 python3 tools/gate.py {project} plan 重新往下过")
    return 0


def stamp_problem(project, stage, prev_seal):
    path = project / "_gate" / f"{stage}.json"
    if not path.is_file():
        return "还没有通过", None
    try:
        stamp = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, UnicodeDecodeError):
        return "戳记已损坏", None
    if not isinstance(stamp, dict) or not isinstance(stamp.get("files"), dict) or stamp.get("stage") != stage:
        return "戳记内容不对", None
    if stamp.get("seal") != seal_of(stamp):
        return "戳记被改过（封印不符）", None
    if stamp.get("style") not in STYLES:
        return "戳记没有记录风格", None
    if declared_style(project) not in (None, stamp["style"]):
        return f"风格声明和戳记不一致（戳记是 {stamp['style']}）", None
    if stamp.get("gate_sha256") != sha256(GATE_FILE):
        return "gate.py 已变化，戳记作废", None
    if stamp.get("prev") != prev_seal:
        return "上一阶段重新通过过，本阶段要重查", None
    for rel, digest in stamp["files"].items():
        p = project / rel
        if not p.is_file():
            return f"文件不见了：{rel}", None
        if sha256(p) != digest:
            return f"文件改过：{rel}", None
    return None, stamp


def check_chain(g):
    prev_seal = None
    stamps = {}
    for stage in STAGES[:STAGES.index(g.stage)]:
        problem, stamp = stamp_problem(g.project, stage, prev_seal)
        if not g.check(problem is None, f"上一阶段戳记有效：{stage}" + (f"（{problem}）" if problem else ""),
                       f"修好后重跑 python3 tools/gate.py {g.project} {stage}，再按顺序往下跑"):
            return None, None
        prev_seal = stamp["seal"]
        stamps[stage] = stamp
    return prev_seal, stamps


def check_tool_integrity(g):
    """工具包是 git 仓库时，闸门和测量脚本必须与已提交版本一致。"""
    inside = run(["git", "-C", ROOT, "rev-parse", "--show-toplevel"], 20)
    if inside.returncode != 0 or Path(inside.stdout.strip()).resolve() != ROOT:
        g.check(True, "闸门完整性：工具包不是 git 仓库，无法比对提交版本")
        return
    tools = (GATE_FILE, AV_SYNC) + ((PIP_CHECK_INPUT, PIP_FONT_CHECK, PIP_TEMPLATE / "qa.mjs") if project_style(g.project) == PIP_STYLE else ())
    rels = [p.relative_to(ROOT).as_posix() for p in tools]
    tracked = run(["git", "-C", ROOT, "ls-files", "--error-unmatch", *rels], 20).returncode == 0
    clean = run(["git", "-C", ROOT, "diff", "--quiet", "HEAD", "--", *rels], 20).returncode == 0
    g.check(tracked and clean, "闸门完整性：gate.py、fix_av_sync.py" + ("、圆窗检查脚本" if len(rels) > 2 else "") + " 与 git 提交一致",
            "恢复这些文件：git checkout -- " + " ".join(rels) + "；不要靠改闸门通过")


# ---------- plan ----------

def sections(text):
    found, name, buf = {}, None, []
    for line in text.splitlines():
        m = re.match(r"^##\s+(.+?)\s*$", line)
        if m and not line.startswith("###"):
            if name:
                found[name] = "\n".join(buf).strip()
            name, buf = m.group(1), []
        elif name:
            buf.append(line)
    if name:
        found[name] = "\n".join(buf).strip()
    return found


def table_rows(text):
    rows = [l.strip() for l in text.splitlines() if l.strip().startswith("|")]
    rows = [[c.strip() for c in r.strip("|").split("|")] for r in rows]
    rows = [r for r in rows if not all(re.fullmatch(r":?-{2,}:?", c or "") for c in r)]
    return rows[0] if rows else [], rows[1:]


def opening_quotes(body):
    parts = re.split(r"^###\s+.+$", body, flags=re.M)[1:]
    quotes = []
    for part in parts:
        m = re.search(r"第一句[:：]\s*[「“\"](.+?)[」”\"]", part)
        quotes.append(m.group(1).strip() if m else "")
    return quotes


def stage_plan(g):
    check_style(g)
    fix = "写 _gate/plan.md。" + PLAN_FORMAT
    plan = g.need("_gate/plan.md", fix)
    lines = g.need("_cut/lines.tsv", "先运行 rc_ingest.py 生成逐字稿")
    check_receipt(g)
    if not plan:
        return
    text = plan.read_text(encoding="utf-8")
    hits = sorted({m.group(0) for m in PLACEHOLDER.finditer(text)})
    g.check(not hits, f"没有占位内容{('：' + '、'.join(hits)) if hits else ''}", "把占位内容换成根据这条素材写出的真实内容")
    sec = sections(text)
    for name in ("内容地图", "切片表", "候选角度", "观众动作", "开头", "标题", "封面字", "正文", "标签", "发布时间", "待确认的词", "风险表"):
        g.check(bool(sec.get(name)), f"章节有内容：{name}", f"补全 ## {name}。{PLAN_FORMAT}")
    g.check(len([l for l in sec.get("内容地图", "").splitlines() if l.strip()]) >= 2, "内容地图至少 2 条", "按时间段写观点、故事、闲聊、敏感段")
    head, rows = table_rows(sec.get("切片表", ""))
    g.check(all(any(w in c for c in head) for w in ("时间段", "时长", "核心观点")) and rows, "切片表有表头和数据行", "切片表表头要含 时间段、时长、核心观点，并至少一行数据")
    _, risk = table_rows(sec.get("风险表", ""))
    g.check(bool(risk), "风险表至少一行", "用 Markdown 表格列风险；确实没有也写一行并说明判断依据")
    cover = norm(sec.get("封面字", "").splitlines()[0] if sec.get("封面字") else "")
    g.check(0 < len(cover) <= COVER_MAX, f"封面字 ≤{COVER_MAX} 字（现在 {len(cover)}）", "## 封面字 第一行只写封面文字")
    g.check(len(norm(sec.get("正文", ""))) >= 20, "正文至少 20 字", "写完整发布正文")
    g.check("#" in sec.get("标签", ""), "标签使用 # 格式", "例如：#面试 #求职")
    g.check(re.search(r"\d{1,2}[:：]\d{2}|\d{1,2}\s*点", sec.get("发布时间", "")), "发布时间含具体时刻", "例如：周三 20:30")
    quotes = opening_quotes(sec.get("开头", ""))
    g.check(2 <= len(quotes) <= 3, f"开头 2–3 版（现在 {len(quotes)}）", "在 ## 开头 下用 ### 分版")
    if not lines:
        return
    transcript = norm("".join(l.split("\t")[-1] for l in lines.read_text(encoding="utf-8").splitlines()))
    normed = [norm(q) for q in quotes]
    g.check(len(set(normed)) == len(normed), "各版开头第一句不重复", "每版用不同的原话开头")
    for i, (raw, q) in enumerate(zip(quotes, normed), 1):
        if not g.check(len(q) >= FIRST_LINE_MIN, f"开头 {i} 写了第一句（≥{FIRST_LINE_MIN} 字）", "写成 第一句：「逐字稿原话」"):
            continue
        g.check(q in transcript, f"开头 {i} 第一句在逐字稿里：「{raw}」", "从 _cut/lines.tsv 逐字复制，不要改写或编造")
    check_plan_quality(g, sec, transcript)


# ---------- cut ----------

def parse_cell(cell):
    if cell.startswith("[") and cell.endswith("]"):
        return cell[1:-1], False, ""
    m = re.fullmatch(r"(.+?)\{(.*)\}", cell)
    return (m.group(1), True, m.group(2)) if m else (cell, True, cell)


def parse_script(path, tokens):
    """与 rc_cut.parse_script 同一语法；返回 (每行 token 列表, 错误)。"""
    rows, cursor = [], 0
    for line_no, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        body = raw.split("#", 1)[0].strip()
        if not body:
            continue
        dropped = body.startswith("~")
        body = body.lstrip("~").strip()
        line_stop = body[-1:] in SENT
        body = body.rstrip("".join(SENT | COMMA))
        row = []
        for cell in filter(None, body.split("|")):
            stop = cell[-1:] in SENT
            cell = cell.rstrip("".join(SENT | COMMA))
            text, keep, shown = parse_cell(cell)
            if cursor >= len(tokens) or tokens[cursor]["t"] != text:
                return None, f"第 {line_no} 行「{text}」与 tokens.json 对不上"
            row.append({"i": cursor, "t": text, "w": tokens[cursor].get("w"), "keep": keep and not dropped, "show": "" if dropped or not keep else shown, "stop": stop})
            cursor += 1
        if row:
            row[-1]["stop"] = row[-1]["stop"] or line_stop
            rows.append(row)
    if cursor != len(tokens):
        return None, f"少了词：写到 {cursor}，应有 {len(tokens)}"
    return rows, None


def edit_signature(rows):
    return [[(t["i"], t["keep"], t["show"]) for t in row] for row in rows]


def sub_width(text):
    return sum(0.55 if c.isascii() else 1 for c in text)


def measure_loudness(path):
    err = run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-map", "0:a:0", "-af", "ebur128=peak=true:framelog=quiet", "-f", "null", "-"]).stderr
    lufs = re.findall(r"I:\s+(-?(?:[\d.]+|inf)) LUFS", err)
    peak = re.findall(r"Peak:\s+(-?(?:[\d.]+|inf)) dBFS", err)
    return (float(lufs[-1]), float(peak[-1])) if lufs and peak else (None, None)


def check_subtitles(g, subs, rows):
    texts = [s[2] for s in subs]
    wide = [t for t in texts if sub_width(t) > MAX_SUB_WIDTH]
    g.check(not wide, f"字幕每行 ≤{MAX_SUB_WIDTH} 字宽" + (f"（超长：{wide[:3]}）" if wide else ""), "在 script.txt 按意群断行后重跑 rc_cut.py、rc_qa.py")
    chars = []
    for row in rows:
        for t in row:
            if t["keep"]:
                chars += [(t["i"], t["w"], t["stop"], t["t"])] * len(norm(t["show"]))
    joined = "".join(norm(t) for t in texts)
    shown = "".join(norm(t["show"]) for row in rows for t in row if t["keep"])
    if not g.check(joined == shown, "字幕内容与断句稿一致", "不要手改 subs.json；改 script.txt 后重跑 rc_cut.py"):
        return
    split, bad_start, pos = [], [], 0
    for text in texts:
        n = len(norm(text))
        if n and pos:
            left, right = chars[pos - 1], chars[pos]
            # 句号、问号、叹号是人定的句界。jieba 在无标点逐字稿上会把算式结果和下一句连成一组（实测「等于二|好的」），数字收尾的断行不算拆词
            numeral_end = left[3] in NUMERALS or left[3].isdigit()
            if left[0] == right[0] or (left[1] is not None and left[1] == right[1] and not left[2] and not numeral_end):
                split.append(text)
        if n and text[0] in NO_LINE_START:
            compound = n > 1 and chars[pos][1] is not None and chars[pos][1] == chars[pos + 1][1]
            if not compound:
                bad_start.append(text)
        pos += n
    g.check(not bad_start, "行首没有虚词 的了着地得" + (f"（{bad_start[:3]}）" if bad_start else ""), "把虚词移到上一行末尾；「得到」「了解」这类完整词不算")
    g.check(not split, "没有把词拆到两行" + (f"（{split[:3]}）" if split else ""), "调整断句，让同一个词留在一行")


def load_glossary():
    """术语表 skills/remotion-cut/glossary.tsv：每行 错词<TAB>正词[<TAB>英文须含]。没有文件就是空表。"""
    rows = []
    if not GLOSSARY.is_file():
        return rows
    for line in GLOSSARY.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.split("#", 1)[0].split("\t")]
        if len(cells) >= 2 and cells[0] and cells[1] and cells[0] != cells[1]:
            rows.append((cells[0], cells[1], cells[2] if len(cells) > 2 else ""))
    return rows


def check_glossary(g, subs):
    shown = norm("".join(s[2] for s in subs))
    left = [f"{wrong}→{right}" for wrong, right, _ in load_glossary() if norm(wrong) in shown]
    g.check(not left, "字幕里没有术语表列出的错词" + (f"（{'、'.join(left)}）" if left else ""),
            "在 script.txt 用 字{改字} 改成正词后重跑 rc_cut.py、rc_qa.py；确实不是错词就请使用者改 skills/remotion-cut/glossary.tsv")


def check_proofread(g, subs, rows, tokens):
    """同音字校对记录：疑点要对得上逐字稿时间和定稿字幕，改过的字必须逐个登记，通读声明要对得上当前字幕。"""
    fix = ("通读 _cut/subs.json 全文，对照上下文查同音字、人名、数字，写 _gate/proofread.md：一行「通读：共 N 条字幕，首行「…」，末行「…」」，"
           "再放 ## 疑点 表格（时间 | 听到 | 定稿 | 理由），时间写逐字稿秒数；没有疑点写「无疑点：理由」。字幕变过就要重读重写")
    p = g.need("_gate/proofread.md", fix)
    if not p:
        return
    g.newer("_gate/proofread.md", "_cut/subs.json", "字幕重新生成过，校对记录过期。" + fix)
    text = p.read_text(encoding="utf-8")
    g.check(not PLACEHOLDER.search(text), "proofread.md 没有占位内容", fix)
    read = re.search(r"通读[:：]\s*共\s*(\d+)\s*条字幕.*?首行[「“\"](.+?)[」”\"].*?末行[「“\"](.+?)[」”\"]", text)
    current = read and int(read.group(1)) == len(subs) and norm(read.group(2)) == norm(subs[0][2]) and norm(read.group(3)) == norm(subs[-1][2])
    g.check(current, f"通读声明对得上当前字幕（{len(subs)} 条，首行「{subs[0][2]}」，末行「{subs[-1][2]}」）", "字幕变了或没写通读声明。" + fix)
    head, found = table_rows(sections(text).get("疑点", ""))
    cols = [column(head, x) for x in ("时间", "听到", "定稿", "理由")]
    shown = norm("".join(s[2] for s in subs))
    listed = []
    if found or head:
        if not g.check(None not in cols, "疑点表头含 时间、听到、定稿、理由", fix):
            return
        t, heard, final, why = cols
        bad = []
        for row in found:
            if len(row) <= max(cols):
                bad.append(" | ".join(row))
                continue
            try:
                at = float(row[t].rstrip("s秒"))
            except ValueError:
                bad.append(f"{row[t]}：时间不是秒数")
                continue
            said, fixed = norm(row[heard]), norm(row[final])
            near = norm("".join(x["t"] for x in tokens if at - PROOF_WINDOW <= x["s"] <= at + PROOF_WINDOW))
            if not said or said not in near:
                bad.append(f"{row[t]}：逐字稿这个时间附近没有「{row[heard]}」")
            elif row[final].strip() not in PROOF_SKIP_FINAL and (not fixed or fixed not in shown):
                bad.append(f"{row[t]}：定稿「{row[final]}」不在当前字幕里")
            elif len(norm(row[why])) < ANSWER_MIN_CHARS:
                bad.append(f"{row[t]}：理由太短")
            listed.append((at, said, fixed))
        g.check(not bad, "疑点逐条对得上逐字稿和定稿字幕" + (f"（{'；'.join(bad[:3])}）" if bad else ""), fix)
    else:
        none = re.search(r"无疑点[:：]\s*(.+)", text)
        g.check(none and len(norm(none.group(1))) >= REVIEW_MIN_CHARS, "没有疑点时写了「无疑点：理由」", fix)
    missed = []
    for row in rows:
        for tok in row:
            if not tok["keep"] or tok["show"] in ("", tok["t"]):
                continue
            at, was, now = tokens[tok["i"]]["s"], norm(tok["t"]), norm(tok["show"])
            if not any(abs(a - at) <= PROOF_WINDOW and was in said and (now in fixed or fixed in now) for a, said, fixed in listed if fixed):
                missed.append(f"{at:.2f}s {tok['t']}→{tok['show']}")
    g.check(not missed, "改过的字都登记在疑点表" + (f"（漏：{'、'.join(missed[:4])}）" if missed else ""), fix)


def stage_cut(g):
    check_receipt(g)
    script = g.need("_cut/script.txt", "先运行 rc_ingest.py")
    raw = g.need("_cut/script.raw.txt", "用当前版本 rc_ingest.py 重新转写；不要把 script.txt 复制成 raw")
    tokens = g.load_json("_cut/tokens.json", "先运行 rc_ingest.py")
    edl = g.load_json("_cut/edl.json", "运行 rc_cut.py")
    subs = g.load_json("_cut/subs.json", "运行 rc_cut.py")
    qa = g.load_json("_cut/qa.json", "运行 rc_qa.py")
    rows = None
    if script and raw and tokens:
        rows, err = parse_script(script, tokens)
        g.check(rows is not None, "script.txt 能对上逐字词表" + (f"（{err}）" if err else ""), "词序不能变，只能用 []、{}、~、标点和换行修改")
        raw_rows, err = parse_script(raw, tokens)
        g.check(raw_rows is not None, "script.raw.txt 是原始转写" + (f"（{err}）" if err else ""), "重新运行 rc_ingest.py，不要手写 raw")
        if rows and raw_rows:
            g.check(edit_signature(rows) != edit_signature(raw_rows), "script.txt 相对原始转写有真实修改（删词、改字、藏字幕或重断行）",
                    "按 editing-rules.md 精剪；只改标点或空白不算")
    if script and edl and subs:
        for rel in ("_cut/edl.json", "_cut/subs.json"):
            g.newer(rel, "_cut/script.txt", "改完 script.txt 后重跑 rc_cut.py")
    if edl and subs and qa:
        for rel in ("_cut/edl.json", "_cut/subs.json"):
            g.newer("_cut/qa.json", rel, "重跑 rc_qa.py")
    if qa and edl:
        g.check(qa.get("frames") == edl.get("frames") and qa.get("segments") == len(edl.get("segs", [])), "qa.json 的帧数和段数对应当前 EDL", "重跑 rc_qa.py")
        g.check(qa.get("audio_frames_expected") == edl.get("frames", 0) * SAMPLES_PER_FRAME, "qa 音频样本数等于 帧数×1600", "重跑 rc_cut.py、rc_qa.py")
        ratio = qa.get("text_ratio")
        g.check(isinstance(ratio, (int, float)) and ratio >= QA_TEXT_RATIO_MIN, f"复听文字匹配率 ≥{QA_TEXT_RATIO_MIN}（现在 {ratio}）", "查 missing_or_changed，修 script.txt 后重跑")
        flags = qa.get("peak_cut_flags")
        g.check(flags == [], f"没有切在波峰的刀口（现在 {len(flags) if isinstance(flags, list) else '无字段'}）", "按 peak_cut_flags 调整断句后重跑 rc_cut.py、rc_qa.py")
    if edl:
        audio_rel = f"public/{edl.get('audio', '')}"
        audio = g.need(audio_rel, "运行 rc_cut.py 生成音频")
        canon = g.need("public/cut_audio.wav", "运行 rc_cut.py 生成音频")
        if audio and canon:
            g.check(sha256(audio) == sha256(canon), "EDL 音频就是 cut_audio.wav", "重跑 rc_cut.py")
        if audio:
            info = run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=duration_ts,sample_rate", "-of", "json", audio]).stdout
            try:
                st = json.loads(info)["streams"][0]
                samples, rate = int(st["duration_ts"]), int(st["sample_rate"])
            except (ValueError, KeyError, IndexError):
                samples, rate = None, None
            want = edl.get("frames", 0) * SAMPLES_PER_FRAME
            g.check(rate == 48000 and samples == want, f"音频样本数与 EDL 一致（{samples}/{want}）", "重跑 rc_cut.py")
            lufs, peak = measure_loudness(audio)
            g.check(lufs is not None and LUFS_MIN <= lufs <= LUFS_MAX, f"实测响度 {LUFS_MIN} 到 {LUFS_MAX} LUFS（现在 {lufs}）", "重跑 rc_cut.py；仍不对就查母版音轨")
            g.check(peak is not None and peak <= PEAK_MAX, f"实测峰值 ≤{PEAK_MAX} dBFS（现在 {peak}）", "重跑 rc_cut.py")
            if qa and lufs is not None:
                g.check(isinstance(qa.get("lufs"), (int, float)) and abs(qa["lufs"] - lufs) <= QA_LUFS_TOLERANCE, "qa.json 响度与实测一致", "重跑 rc_qa.py，不要手写 qa.json")
    if subs and rows:
        check_subtitles(g, subs, rows)
        check_glossary(g, subs)
        check_proofread(g, subs, rows, tokens)
        plan = (g.project / "_gate/plan.md").read_text(encoding="utf-8")
        openings = [norm(q) for q in opening_quotes(sections(plan).get("开头", ""))]
        shown = norm("".join(s[2] for s in subs))
        spoken = norm("".join(t["t"] for row in rows for t in row if t["keep"]))
        g.check(any(shown.startswith(o[:OPENING_MATCH_CHARS]) or spoken.startswith(o[:OPENING_MATCH_CHARS]) for o in openings if o),
                "成片开头用的是 plan.md 里的一版", "把选定开头放到最前；换了开头就先更新 plan.md 并重跑 plan")
        check_payoff(g, plan, subs, rows)


# ---------- confirmations ----------

def literal_message(path):
    return "\n".join(l for l in path.read_text(encoding="utf-8").splitlines() if not l.lstrip().startswith("#")).strip()


def check_confirmation(g, rel, prior):
    what = "气口预览" if "cut" in rel else "导出"
    fix = (f"停下，把{what}给使用者看。只有收到回复后，才把使用者原话逐字写进 {rel}；全自动模式写 FULL_AUTO: 加使用者要求全自动的原话。"
           "没有原话绝不能创建这个文件")
    p = g.need(rel, fix)
    if not p:
        return False
    text = literal_message(p)
    auto = text.startswith("FULL_AUTO:")
    body = text[len("FULL_AUTO:"):].strip() if auto else text
    g.check(len(norm(body)) >= 2, "确认文件含使用者原话", fix)
    g.check(not PLACEHOLDER.search(body), "确认内容不是占位", fix)
    g.check(not THIRD_PERSON.search(body), "确认内容是原话，不是转述（如「用户已确认」）", fix)
    if auto:
        g.check(FULL_AUTO_WORD.search(body), "FULL_AUTO 后是使用者要求全自动的原话", fix)
    else:
        g.check(not NEGATIVE.search(body), "原话不是否定或修改意见", "先按使用者意见修改，改完重新过闸门并再次确认")
    newest = max((mtime(g.path(f)) for f in prior["files"]), default=0)
    return g.check(mtime(p) > newest, f"确认晚于最新的{what}证据", f"内容变过，要重新给使用者看。{fix}")


def stage_preview(g, stamps):
    check_confirmation(g, "_gate/user_confirmed_cut.txt", stamps["cut"])
    edl = json.loads(g.path("_cut/edl.json").read_text(encoding="utf-8"))
    p = g.need("src/edl_preview.ts", "重跑 rc_cut.py")
    if p:
        m = re.search(r"export const EDL = (\{.*?\});\n", p.read_text(encoding="utf-8"))
        try:
            data = json.loads(m.group(1)) if m else {}
        except ValueError:
            data = {}
        g.check(data.get("frames") == edl["frames"] and data.get("segs") == edl["segs"], "Studio 预览数据就是当前 EDL", "重跑 rc_cut.py")
    root = g.need("src/Root.tsx", "工程缺 Root.tsx", track=False)
    if root:
        g.check('id="A-气口预览"' in root.read_text(encoding="utf-8"), "Root 里有 A-气口预览", "重跑 rc_ingest.py 或手动补 Composition")


# ---------- package ----------

def ts_const(text, name):
    m = re.search(rf"export const {name}\b[^=]*=\s*(.+?);\s*$", text, re.M)
    if not m:
        return None
    try:
        return json.loads(m.group(1))
    except ValueError:
        return None


def strip_comments(code):
    code = re.sub(r"\{\s*/\*.*?\*/\s*\}", "", code, flags=re.S)
    code = re.sub(r"/\*.*?\*/", "", code, flags=re.S)
    return re.sub(r"(^|\s)//.*$", "", code, flags=re.M)


def has_foreground(code):
    m = re.search(r"<Clip\b.*?>(.*)</Clip>", code, re.S)
    if not m:
        return False
    for block in re.findall(r"<Appear\b.*?>(.*?)</Appear>", m.group(1), re.S):
        if re.search(r"<(?!Sfx\b)[A-Z]\w*", block):
            return True
    return False


def font_cmaps(paths):
    code = ("import json,sys\nfrom fontTools.ttLib import TTFont\n"
            "print(json.dumps({p: sorted(TTFont(p, lazy=True).getBestCmap()) for p in sys.argv[1:]}))")
    r = run([sys.executable, "-c", code, *paths], 120, cwd=ROOT)
    if r.returncode:
        return None, r.stderr.strip().splitlines()[-1] if r.stderr.strip() else "fontTools 运行失败"
    return {k: set(v) for k, v in json.loads(r.stdout).items()}, None


def visible(chars):
    return {c for c in chars if not c.isspace() and c.isprintable()}


def is_cjk(c):
    return "\u3400" <= c <= "\u9fff" or "\uf900" <= c <= "\ufaff"


def check_fonts(g, clips, data_text, behind_items):
    fv = g.need("src/fontVersion.ts", "运行 subset_font.sh")
    if not fv:
        return
    names = dict(re.findall(r"(houzun|sub):\s*\"([^\"]+)\"", fv.read_text(encoding="utf-8")))
    rels = {k: f"public/fonts/{names.get(k, '缺失')}" for k in ("houzun", "sub")}
    rels["en"] = "public/fonts/Cherolina.otf"
    if not all([g.need(r, "运行 subset_font.sh") for r in rels.values()]):
        return
    cmaps, err = font_cmaps([str(g.path(r)) for r in rels.values()])
    if not g.check(cmaps is not None, "能读取字体字符表" + (f"（{err}）" if err else ""), "运行 ./setup.sh 安装 fonttools 和 brotli"):
        return
    has = {k: cmaps[str(g.path(r))] for k, r in rels.items()}
    need_sub, need_key, need_en, other = set(), set(), set(), set()
    for n in clips:
        subs = ts_const(data_text, f"{n.upper()}_SUBS") or []
        for s in subs:
            need_sub |= visible(s[2]) | visible(s[3] if len(s) > 3 else "")
        code = strip_comments(g.path(f"src/{n.upper()}.tsx").read_text(encoding="utf-8")) if g.path(f"src/{n.upper()}.tsx").exists() else ""
        title = re.search(r"title=\{\[(.*?)\]\}", code, re.S)
        if title:
            parts = re.findall(r"\"([^\"]*)\"", title.group(1))
            for part in parts[:2]:
                need_key |= visible(part)
            for part in parts[2:]:
                need_en |= visible(part.lower())
        other |= {c for c in code if is_cjk(c)}
    for item in behind_items:
        need_key |= visible(item.get("zh", ""))
        need_en |= visible(str(item.get("en", "")).lower())
    def report(label, chars, available):
        miss = sorted(c for c in chars if ord(c) not in available)
        g.check(not miss, f"{label}覆盖全部字符（{len(chars)} 个）" + (f"，缺：{''.join(miss[:12])}" if miss else ""), "重跑 subset_font.sh；字体本身没有的字要换词或换字体")
    report("字幕字体 ", need_sub, has["sub"])
    report("猴尊宋体 ", need_key, has["houzun"])
    report("英文字体 ", need_en, has["en"])
    report("前景文字字体 ", other, has["houzun"] | has["sub"])


def image_info(path):
    r = run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0", path], 30)
    try:
        w, h = r.stdout.strip().split(",")[:2]
        size = (int(w), int(h))
    except ValueError:
        return None, 0
    stats = run(["ffmpeg", "-v", "info", "-i", path, "-vf", "signalstats,metadata=print:file=-", "-frames:v", "1", "-f", "null", "-"], 60).stdout
    lo = re.search(r"YMIN=(\d+)", stats)
    hi = re.search(r"YMAX=(\d+)", stats)
    return size, int(hi.group(1)) - int(lo.group(1)) if lo and hi else 0


def review_sections(text):
    found, name, buf = {}, None, []
    for line in text.splitlines():
        m = re.match(r"^#{2,4}\s+(sheet_\S+\.jpg)\s*$", line)
        if m:
            if name:
                found[name] = "\n".join(buf)
            name, buf = m.group(1), []
        elif name:
            buf.append(line)
    if name:
        found[name] = "\n".join(buf)
    return found


def check_review(g, clips, frames_by_clip, sources):
    fix = "运行 review.sh，用能看图的工具逐张看，再写 _gate/review.md（每张：### sheet_c1_0.jpg / 检查：… / 修复：…）。看不了图就停下告诉使用者"
    sheets = []
    for n in clips:
        got = sorted(g.path("out/seq").glob(f"sheet_{n}_*.jpg")) if g.path("out/seq").is_dir() else []
        frames = frames_by_clip.get(n, 0)
        want = math.ceil(math.ceil(frames / 30) / SHEET_FRAMES) if frames else 0
        g.check(want > 0 and len(got) == want, f"{n} 联系表数量正确（{len(got)}/{want}）", f"删掉 out/seq/sheet_{n}_*.jpg 后重跑 review.sh")
        sheets += got
    newest_src = max((mtime(g.path(s)) for s in sources if g.path(s).exists()), default=0)
    for s in sheets:
        rel = s.relative_to(g.project).as_posix()
        g.files.add(rel)
        g.check(mtime(s) > newest_src, f"{s.name} 比 src 和包装数据新", "代码改过，重跑 review.sh 并重新看图")
        size, contrast = image_info(s)
        g.check(size == (SHEET_W, SHEET_H) and contrast >= SHEET_MIN_CONTRAST, f"{s.name} 是真实联系表（尺寸 {size}，亮度范围 {contrast}）", "只能用 review.sh 生成，不能放假图")
    check_review_notes(g, sheets, fix)


def check_review_notes(g, sheets, fix):
    review = g.need("_gate/review.md", fix)
    if not review:
        return
    if sheets:
        for s in sheets:
            g.newer("_gate/review.md", s.relative_to(g.project).as_posix(), "看完最新联系表后更新 review.md")
    text = review.read_text(encoding="utf-8")
    g.check(not PLACEHOLDER.search(text), "review.md 没有占位内容", fix)
    listed = review_sections(text)
    names = {s.name for s in sheets}
    g.check(set(listed) == names, "review.md 逐张列出全部联系表", fix)
    seen = []
    for name in sorted(names):
        body = listed.get(name, "")
        checked = re.search(r"检查[:：]\s*(.+)", body)
        fixed = re.search(r"修复[:：]\s*(.+)", body)
        ok = checked and len(norm(checked.group(1))) >= REVIEW_MIN_CHARS and fixed and fixed.group(1).strip()
        g.check(ok, f"{name} 写了检查内容和修复情况", fix)
        if checked:
            seen.append(norm(checked.group(1)))
    g.check(len(seen) == len(set(seen)), "每张联系表的检查记录不是复制粘贴", "按每张实际画面分别写")


def split_pair(line):
    """「中文字幕 | English」或用 Tab 分隔；没有分隔符时中文部分为空。"""
    m = re.match(r"^(.*?)\s*(?:\t|\|)\s*(.*)$", line)
    return (m.group(1).strip(), m.group(2).strip()) if m else ("", line.strip())


def check_glossary_en(g, n, zh_lines, en_lines):
    """术语表第三列：中文字幕出现正词时，这一行或相邻行的英文要含指定译法。"""
    if len(zh_lines) != len(en_lines):
        return
    for _, right, english in load_glossary():
        if not english:
            continue
        bad = []
        for i, zh in enumerate(zh_lines):
            near = " ".join(en_lines[max(0, i - 1):i + 2]).lower()
            if norm(right) in norm(zh) and english.lower() not in near:
                bad.append(zh)
        g.check(not bad, f"{n} 「{right}」的英文用了 {english}" + (f"（没有：{bad[:3]}）" if bad else ""), f"这几行英文按术语表改成含 {english} 的译法")


def stage_package(g):
    check_receipt(g)
    subs_files = sorted(g.path("_work").glob("*_subs.json")) if g.path("_work").is_dir() else []
    clips = [f.name.split("_")[0] for f in subs_files]
    if not g.check(bool(clips), "找到切片字幕 _work/<id>_subs.json", "运行 rc_finalize.py <工程> c1"):
        return
    data_path = g.need("src/data.ts", "运行 make_data.py")
    data_text = data_path.read_text(encoding="utf-8") if data_path else ""
    spec = g.load_json("_work/behind_spec.json", "写 _work/behind_spec.json") or {}
    behind_path = g.need("src/behind.ts", "运行 behind_place.py")
    behind_text = behind_path.read_text(encoding="utf-8") if behind_path else ""
    cut_subs = json.loads(g.path("_cut/subs.json").read_text(encoding="utf-8"))
    template = TEMPLATE_C1.read_text(encoding="utf-8") if TEMPLATE_C1.exists() else None
    root_path = g.need("src/Root.tsx", "工程缺 Root.tsx")
    root = root_path.read_text(encoding="utf-8") if root_path else ""
    ids = re.findall(r'<Composition\s+id="([^"]+)"', root)
    g.check(not any("示例" in i for i in ids), f"Root id 已改名（{ids}）", "把 C1-示例 改成 C1-片名")
    frames_by_clip, behind_items = {}, []
    for n in clips:
        up = n.upper()
        subs_rel = f"_work/{n}_subs.json"
        subs = g.load_json(subs_rel, "运行 rc_finalize.py") or []
        g.load_json(f"_work/{n}_segs.json", "运行 rc_finalize.py")
        if n == "c1":
            g.check([s[2] for s in subs] == [s[2] for s in cut_subs], "包装字幕与确认版气口一致", "重跑 rc_finalize.py；改字要回到 script.txt")
        en = g.need(f"_work/en/{n}.txt", f"按字幕逐行写 _work/en/{n}.txt，每行：中文字幕 | English")
        pairs = [split_pair(l) for l in en.read_text(encoding="utf-8").strip().split("\n")] if en else []
        en_lines = [e for _, e in pairs]
        g.check(len(en_lines) == len(subs) and all(l.strip() for l in en_lines), f"{n} 英文行数等于字幕（{len(en_lines)}/{len(subs)}）", "一条字幕对应一行，写成：中文字幕 | English，不留空行")
        stale = [f"第 {i} 行「{z}」≠「{s[2]}」" for i, ((z, _), s) in enumerate(zip(pairs, subs), 1) if z != s[2]]
        g.check(len(pairs) == len(subs) and not stale, f"{n} 英文对应当前中文字幕" + (f"（过期：{'；'.join(stale[:3])}）" if stale else ""),
                f"中文改过，英文要重翻。_work/en/{n}.txt 每行写成：当前中文字幕 | English，逐行对着中文重写后跑 make_data.py")
        check_glossary_en(g, n, [s[2] for s in subs], en_lines)
        bad = [l for l in en_lines if EN_PUNCT.search(re.sub(r"(?<=\d),(?=\d{3})", "", l)) or re.search(r"(^|\s)'|'(\s|$)", l)]
        g.check(not bad, f"{n} 英文没有标点" + (f"（{bad[:2]}）" if bad else ""), "删掉标点；单词内撇号和连字符可以保留")
        table = ts_const(data_text, f"{up}_SUBS")
        g.check(table is not None and [s[2] for s in table] == [s[2] for s in subs] and [s[3] for s in table] == [l.strip() for l in en_lines],
                f"{n} data.ts 与字幕、英文一致", "运行 make_data.py")
        dur = ts_const(data_text, f"{up}_DUR")
        if g.check(isinstance(dur, (int, float)) and dur > 0, f"{n} data.ts 有时长", "运行 make_data.py"):
            frames_by_clip[n] = math.floor(dur * FPS + 0.5)
        items = spec.get(n, []) if isinstance(spec, dict) else []
        g.check(BEHIND_MIN <= len(items) <= BEHIND_MAX, f"{n} 人后大字 {BEHIND_MIN}–{BEHIND_MAX} 个（现在 {len(items)}）", "在 behind_spec.json 选判断词和金句，再跑 behind_place.py")
        placed = ts_const(behind_text, f"BEHIND_{up}")
        g.check(placed is not None and [x.get("zh") for x in placed] == [x.get("zh") for x in items], f"{n} behind.ts 已按 spec 生成全部大字", "运行 behind_place.py，处理被跳过的词")
        behind_items += items
        c_rel = f"src/{up}.tsx"
        c_path = g.need(c_rel, f"重写 {c_rel}")
        if c_path:
            source = c_path.read_text(encoding="utf-8")
            code = strip_comments(source)
            left = [w for w in TEMPLATE_LEFTOVERS if w in source]
            g.check(template is not None and source.split() != template.split() and not left, f"{c_rel} 已按本片重写" + (f"（残留：{left}）" if left else ""), "按台词重写分镜，删掉模板内容")
            g.check(has_foreground(code), f"{c_rel} 有前景母题（Appear 内有组件）", "至少放一个贯穿母题或真图卡")
            check_originality(g, c_rel, source, subs)
        g.check(any(i.startswith(f"{up}-") for i in ids), f"Root 有 {up}-片名", f"在 Root.tsx 加 {up}-片名")
    for rel in sorted(p.relative_to(g.project).as_posix() for p in g.path("src").glob("*.ts*")):
        g.files.add(rel)
    tsc = _node_bin(g.project, "tsc")
    if g.check(tsc.exists(), "工程已安装 TypeScript", f"运行 npm --prefix {g.project} install"):
        r = run([tsc, "--noEmit", "-p", g.project], 300, cwd=g.project)
        tail = "\n".join((r.stdout + r.stderr).strip().splitlines()[:8])
        g.check(r.returncode == 0, "tsc 通过", f"修掉这些类型错误：\n{tail}")
    check_fonts(g, clips, data_text, behind_items)
    if g.path("src/fontVersion.ts").exists():
        names = re.findall(r"\"([^\"]+\.woff2)\"", g.path("src/fontVersion.ts").read_text(encoding="utf-8"))
        g.files.update(f"public/fonts/{x}" for x in names if g.path(f"public/fonts/{x}").exists())
    sources = sorted(g.files - {"_gate/review.md"})
    sources = [s for s in sources if s.startswith("src/") or s.startswith("_work/")]
    check_review(g, clips, frames_by_clip, sources)
    placed_by_clip = {n: ts_const(behind_text, f"BEHIND_{n.upper()}") or [] for n in clips}
    subs_by_clip = {n: json.loads(g.path(f"_work/{n}_subs.json").read_text(encoding="utf-8")) for n in clips}
    check_storyboard(g, clips, subs_by_clip, placed_by_clip, frames_by_clip)
    for n in clips:
        comp = next((i for i in ids if i.startswith(f"{n.upper()}-")), None)
        if comp:
            check_rhythm(g, n, comp, subs_by_clip[n])
    check_rounds(g)


# ---------- export ----------

def av_offset(final, aroll):
    code = ("import sys\nsys.path.insert(0, sys.argv[1])\nfrom fix_av_sync import measure\n"
            "print(measure(sys.argv[2], sys.argv[3]))")
    r = run([sys.executable, "-c", code, AV_SYNC.parent, final, aroll], 300, cwd=AV_SYNC.parent)
    if r.returncode:
        return None, (r.stderr.strip().splitlines() or ["测量失败"])[-1]
    try:
        return float(r.stdout.strip().splitlines()[-1]), None
    except (ValueError, IndexError):
        return None, "测量没有输出"


def parse_mp4_args(values, clips):
    mapping = {}
    for value in values or []:
        if "=" in value and value.split("=", 1)[0] in clips:
            k, v = value.split("=", 1)
            mapping[k] = v
        elif len(clips) == 1:
            mapping[clips[0]] = value
    return mapping


def stage_export(g, stamps, mp4_args):
    check_confirmation(g, "_gate/user_confirmed_export.txt", stamps["package"])
    is_pip = g.style == PIP_STYLE
    clips = ["main"] if is_pip else sorted(f.name.split("_")[0] for f in g.path("_work").glob("*_subs.json"))
    mapping = parse_mp4_args(mp4_args, clips)
    if not g.check(set(mapping) == set(clips), f"每条切片都给了成片（{sorted(mapping)}/{clips}）", "加参数：--mp4 <成片>；多条用 --mp4 c1=a.mp4 --mp4 c2=b.mp4"):
        return {}
    data_text = "" if is_pip else g.path("src/data.ts").read_text(encoding="utf-8")
    confirm = g.path("_gate/user_confirmed_export.txt")
    newest = max([mtime(g.path(f)) for f in stamps["package"]["files"]] + ([mtime(confirm)] if confirm.exists() else []))
    external = {}
    for n, value in mapping.items():
        mp4 = Path(value).expanduser().resolve()
        if not g.check(mp4.is_file() and mp4.stat().st_size > 0, f"{n} 成片存在：{mp4}", "先运行 export.sh"):
            continue
        external[n] = mp4
        g.check(mtime(mp4) > newest, f"{n} 成片晚于最新包装和导出确认", "改过内容后要重新导出")
        info = run(["ffprobe", "-v", "error", "-count_packets", "-show_streams", "-of", "json", mp4], 600).stdout
        try:
            streams = json.loads(info)["streams"]
        except (ValueError, KeyError):
            streams = []
        video = next((s for s in streams if s.get("codec_type") == "video"), {})
        audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
        g.check((video.get("width"), video.get("height")) == (1080, 1920), f"{n} 分辨率 1080×1920（现在 {video.get('width')}×{video.get('height')}）", "用 export.sh 按原生分辨率导出")
        g.check(video.get("r_frame_rate") == "30/1" and video.get("avg_frame_rate") == "30/1", f"{n} 帧率 30fps（现在 {video.get('avg_frame_rate')}）", "用 export.sh 重新导出")
        if is_pip:
            want = pip_config_frames(g.project)
        else:
            dur = ts_const(data_text, f"{n.upper()}_DUR")
            want = math.floor(dur * FPS + 0.5) if isinstance(dur, (int, float)) else None
        got = int(video.get("nb_read_packets", -1))
        g.check(got == want, f"{n} 帧数等于 Composition（{got}/{want}）", "重新导出，或运行 sync_duration.py 后重过 package")
        colors = (video.get("color_space"), video.get("color_transfer"), video.get("color_primaries"))
        g.check(colors == ("bt709", "bt709", "bt709"), f"{n} BT.709（现在 {colors}）", "用 export.sh（--color-space=bt709）重新导出")
        if not g.check(audio is not None, f"{n} 有音轨", "重新导出并带上人声"):
            continue
        decode = run(["ffmpeg", "-v", "error", "-xerror", "-i", mp4, "-map", "0:v:0", "-map", "0:a:0", "-f", "null", "-"], 3600)
        g.check(decode.returncode == 0 and not decode.stderr.strip(), f"{n} 整条解码无错误", "重新导出；报错摘要：" + decode.stderr.strip()[:200])
        lufs, peak = measure_loudness(mp4)
        g.check(lufs is not None and LUFS_MIN <= lufs <= LUFS_MAX, f"{n} 响度 {LUFS_MIN} 到 {LUFS_MAX} LUFS（现在 {lufs}）", "调整人声或 BGM 音量后重新导出")
        g.check(peak is not None and peak <= PEAK_MAX, f"{n} 峰值 ≤{PEAK_MAX} dBFS（现在 {peak}）", "压低峰值后重新导出")
        aroll_rel = "public/aroll.mp4" if is_pip else f"public/aroll_{n}.mp4"
        aroll = g.need(aroll_rel, "运行 rc_finalize.py")
        if aroll:
            offset, err = av_offset(mp4, aroll)
            shown = "无法测量" if offset is None else f"{offset * 1000:+.1f} ms"
            g.check(offset is not None and abs(offset) <= AV_OFFSET_MAX, f"{n} 音画偏移 ≤10 ms（{shown}）", "用 export.sh 重新导出；" + (err or "不要手改音轨"))
    return external


# ---------- 阅读回执 ----------

def case_sources(style, case):
    if not case or Path(case).name != case:
        return []
    if style == PIP_STYLE:
        return sorted((PIP_CASES / case / "src/scenes").glob("*.tsx"))
    return sorted((ROOT / "cases" / case / "src").glob("C*.tsx"))


def receipt_docs(stage, case, style=BEHIND_STYLE):
    docs = list(PIP_RECEIPT_DOCS if stage == "package" and style == PIP_STYLE else RECEIPT_DOCS.get(stage, []))
    if stage == "package" and case:
        found = case_sources(style, case)
        docs += [found[0].relative_to(ROOT).as_posix()] if found else []
    return docs


def cmd_receipt(project, stage, case):
    if stage not in RECEIPT_DOCS:
        print(f"❌ {stage} 阶段不需要阅读回执")
        return 2
    style = project_style(project)
    if stage == "package" and not case_sources(style, case):
        names = "、".join(p.name for p in sorted((PIP_CASES if style == PIP_STYLE else ROOT / "cases").glob("0*")))
        print(f"❌ package 要用 --case 选一个案例：{names}")
        return 2
    rng = secrets.SystemRandom()
    items = []
    for rel in receipt_docs(stage, case, style):
        path = ROOT / rel
        if not path.is_file():
            print(f"❌ 缺文档：{rel}")
            return 1
        lines = path.read_text(encoding="utf-8").splitlines()
        pool = [i for i, l in enumerate(lines, 1) if len(norm(l)) >= RECEIPT_MIN_CHARS]
        items.append({"doc": rel, "sha256": sha256(path), "lines": sorted(rng.sample(pool, min(RECEIPT_LINES, len(pool))))})
    out = project / "_gate/receipts"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{stage}.challenge.json").write_text(json.dumps({"stage": stage, "case": case, "style": style, "items": items}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (out / f"{stage}.md").unlink(missing_ok=True)
    print(f"读完下面的文档，把每行内容写进 {out / (stage + '.md')}，格式：- 文档路径:行号: 这一行写了什么")
    for item in items:
        print(f"{item['doc']}: {', '.join(map(str, item['lines']))}")
    return 0


def check_receipt(g):
    rel = f"_gate/receipts/{g.stage}.challenge.json"
    fix = f"运行 python3 tools/gate.py receipt {g.project} {g.stage}" + (" --case <案例>" if g.stage == "package" else "") + "，读文档后写回执"
    challenge = g.load_json(rel, fix)
    answer = g.need(f"_gate/receipts/{g.stage}.md", fix)
    if not challenge or not answer:
        return None
    if g.stage == "package":
        g.check(challenge.get("style", BEHIND_STYLE) == g.style, f"阅读回执对应当前风格 {g.style}", fix)
    text = answer.read_text(encoding="utf-8")
    for item in challenge.get("items", []):
        path = ROOT / item["doc"]
        if not g.check(path.is_file() and sha256(path) == item["sha256"], f"回执文档未变：{item['doc']}", fix):
            continue
        lines = path.read_text(encoding="utf-8").splitlines()
        wrong = []
        for n in item["lines"]:
            m = re.search(rf"^\s*[-*]?\s*{re.escape(item['doc'])}:{n}[:：]\s*(.+)$", text, re.M)
            said = norm(m.group(1)) if m else ""
            if SequenceMatcher(None, said, norm(lines[n - 1]), autojunk=False).ratio() < RECEIPT_MIN_RATIO:
                wrong.append(n)
        g.check(not wrong, f"回执内容正确：{item['doc']}" + (f"（第 {wrong} 行不对）" if wrong else ""), "打开文档读对应行，按原意写回")
    return challenge


# ---------- 内容质量 ----------

def column(head, name):
    return next((i for i, c in enumerate(head) if name in c), None)


def opening_parts(body):
    found = []
    for part in re.split(r"^###\s+.+$", body, flags=re.M)[1:]:
        first = re.search(r"第一句[:：]\s*[「“\"](.+?)[」”\"]", part)
        payoff = re.search(r"兑现句[:：]\s*[「“\"](.+?)[」”\"]", part)
        sec = re.search(r"兑现秒[:：]\s*([\d.]+)", part)
        screens = {int(a): (b, c.strip()) for a, b, c in re.findall(r"筛([1-5])[:：]\s*(是|否)[，,:：\s—-]*(.*)", part)}
        found.append({"first": first.group(1) if first else "", "payoff": payoff.group(1) if payoff else "",
                      "sec": float(sec.group(1)) if sec else None, "screens": screens})
    return found


def check_plan_quality(g, sec, transcript):
    head, rows = table_rows(sec.get("候选角度", ""))
    a, v, r = column(head, "角度"), column(head, "结论"), column(head, "理由")
    if g.check(None not in (a, v, r) and len(rows) >= MIN_ANGLES, f"候选角度 ≥{MIN_ANGLES} 个（现在 {len(rows)}）", "列出真实比较过的角度"):
        chosen = [x for x in rows if "选用" in x[v]]
        rejected = [x for x in rows if "选用" not in x[v]]
        g.check(len(chosen) == 1, "候选角度只选用一个", "结论列写 选用 或 放弃")
        reasons = [norm(x[r]) for x in rejected]
        g.check(all(len(x) >= ANSWER_MIN_CHARS for x in reasons) and len(set(reasons)) == len(reasons), "每个放弃的角度有不同的具体理由", "逐条写为什么不选")
        g.check(len({norm(x[a]) for x in rows}) == len(rows), "候选角度互不重复", "换成真正不同的角度")
    head, rows = table_rows(sec.get("观众动作", ""))
    k, ans, quote = column(head, "动作"), column(head, "回答"), column(head, "原话")
    if g.check(None not in (k, ans, quote), "观众动作表头含 动作、回答、原话", PLAN_FORMAT):
        answers = []
        for action in AUDIENCE_ACTIONS:
            row = next((x for x in rows if action in x[k]), None)
            said = norm(row[quote]) if row else ""
            g.check(row and len(norm(row[ans])) >= ANSWER_MIN_CHARS and len(said) >= FIRST_LINE_MIN and said in transcript,
                    f"观众动作「{action}」有回答和逐字稿原话", "写清观众为什么这样做，并引用 lines.tsv 里的原话")
            if row:
                answers.append(norm(row[ans]))
        g.check(len(set(answers)) == len(answers), "五个观众动作的回答互不重复", "每个动作单独回答")
    for i, o in enumerate(opening_parts(sec.get("开头", "")), 1):
        said = norm(o["payoff"])
        g.check(len(said) >= FIRST_LINE_MIN and said in transcript, f"开头 {i} 兑现句在逐字稿里", "写 兑现句：「逐字稿原话」")
        g.check(o["sec"] is not None and o["sec"] <= PAYOFF_MAX, f"开头 {i} {PAYOFF_MAX:.0f} 秒内兑现（写的是 {o['sec']}）", "把爆点提前，或换开头")
        want = {1: "是", 2: "是", 3: "是", 4: "是", 5: "否"}
        good = [q for q, w in want.items() if q in o["screens"] and o["screens"][q][0] == w and len(norm(o["screens"][q][1])) >= ANSWER_MIN_CHARS]
        g.check(len(good) == 5, f"开头 {i} 过五问并写证据（{len(good)}/5）", "筛1–4 答 是，筛5（换账号也能用吗）答 否，每条写具体证据；答不了就改开头")
        evidence = [norm(x[1]) for x in o["screens"].values()]
        g.check(len(set(evidence)) == len(evidence), f"开头 {i} 五问证据互不重复", "每问写各自的证据")
        g.check(not STOCK.search(o["first"]), f"开头 {i} 没用烂大街句式", "换成这条素材独有的说法")
    written = "\n".join(sec.get(n, "") for n in ("标题", "封面字", "正文"))
    stock = sorted({m.group(0) for m in STOCK.finditer(written)})
    g.check(not stock, "文案没有烂大街句式" + (f"（{'、'.join(stock)}）" if stock else ""), "按 hook-patterns 第 7 节换壳")
    banned = sorted({m.group(0) for m in COPY_BANNED.finditer(written)})
    g.check(not banned, "文案没有禁用词" + (f"（{'、'.join(banned)}）" if banned else ""), "改成口语，不用这些词")


def check_payoff(g, plan_text, subs, rows):
    parts = opening_parts(sections(plan_text).get("开头", ""))
    shown = norm("".join(s[2] for s in subs))
    spoken = norm("".join(t["t"] for row in rows for t in row if t["keep"]))
    used = next((o for o in parts if norm(o["first"]) and (shown.startswith(norm(o["first"])[:OPENING_MATCH_CHARS]) or spoken.startswith(norm(o["first"])[:OPENING_MATCH_CHARS]))), None)
    if not used:
        return
    at = shown.find(norm(used["payoff"]))
    if at < 0:   # 兑现句引的是逐字稿，字幕可能用 字{改字} 校过：按词映射回字幕位置
        spoken_at = spoken.find(norm(used["payoff"]))
        if spoken_at >= 0:
            heard = seen = 0
            for t in (t for row in rows for t in row if t["keep"]):
                if heard + len(norm(t["t"])) > spoken_at:
                    at = seen
                    break
                heard += len(norm(t["t"]))
                seen += len(norm(t["show"]))
    when, pos = None, 0
    if at >= 0:
        for s in subs:
            pos += len(norm(s[2]))
            if pos > at:
                when = s[0]
                break
    g.check(when is not None and when <= PAYOFF_MAX, f"成片 {PAYOFF_MAX:.0f} 秒内出现兑现句（实际 {when}）", "把兑现句提前到 15 秒内，改完重跑 rc_cut.py、rc_qa.py")


# ---------- 分镜 ----------

def beat_time(text):
    m = re.fullmatch(r"\s*([\d.]+)\s*s?\s*[-–~到]\s*([\d.]+)\s*s?\s*", text)
    return (float(m.group(1)), float(m.group(2))) if m else None


def window_text(subs, a, b):
    return norm("".join(s[2] for s in subs if s[1] >= a and s[0] <= b))


def is_subsequence(word, text):
    it = iter(text)
    return all(c in it for c in word)


def check_storyboard(g, clips, subs_by_clip, placed_by_clip, frames_by_clip):
    fix = "写 _gate/storyboard.md：每条 ## c1 下放表格（时间 | 口播 | 画面 | 画面比耳朵多给了什么），## c1 人后大字 下放表格（词 | 时间 | 原话 | 判断理由）"
    p = g.need("_gate/storyboard.md", fix)
    if not p:
        return
    text = p.read_text(encoding="utf-8")
    g.check(not PLACEHOLDER.search(text), "分镜没有占位内容", fix)
    sec = sections(text)
    for n in clips:
        subs = subs_by_clip[n]
        dur = frames_by_clip.get(n, 0) / FPS
        head, rows = table_rows(sec.get(n, ""))
        cols = [column(head, x) for x in ("时间", "口播", "画面", "多给")]
        if not g.check(None not in cols, f"{n} 分镜表头完整", fix):
            continue
        t, say, vis, gain = cols
        need = max(BEAT_MIN, math.ceil(dur / BEAT_SECONDS))
        g.check(len(rows) >= need, f"{n} 分镜 ≥{need} 拍（现在 {len(rows)}）", "按台词补全分镜")
        answers, repeat, empty, offbeat, bad_time = [], [], [], [], []
        for row in rows:
            span = beat_time(row[t])
            if not span or span[0] >= span[1] or span[1] > dur + 0.5:
                bad_time.append(row[t])
                continue
            spoken, visual, answer = norm(row[say]), norm(row[vis]), norm(row[gain])
            if not spoken or spoken not in window_text(subs, span[0] - 1, span[1] + 1):
                offbeat.append(row[t])
            if not visual or spoken in visual or SequenceMatcher(None, spoken, visual, autojunk=False).ratio() >= VISUAL_REPEAT_RATIO:
                repeat.append(row[t])
            if len(answer) < ANSWER_MIN_CHARS or SequenceMatcher(None, spoken, answer, autojunk=False).ratio() >= VISUAL_REPEAT_RATIO:
                empty.append(row[t])
            answers.append(answer)
        g.check(not bad_time, f"{n} 分镜时间有效" + (f"（{bad_time[:3]}）" if bad_time else ""), "时间写成 12.0-15.5，且不超过片长")
        g.check(not offbeat, f"{n} 每拍口播对得上该时段字幕" + (f"（{offbeat[:3]}）" if offbeat else ""), "从该时段字幕逐字引用")
        g.check(not repeat, f"{n} 画面不是字幕复述" + (f"（{repeat[:3]}）" if repeat else ""), "写观众看到的东西，不要把台词再打一遍")
        g.check(not empty, f"{n} 每拍回答了画面多给什么" + (f"（{empty[:3]}）" if empty else ""), "写清耳朵听不到、画面补上的信息")
        g.check(len(set(answers)) == len(answers), f"{n} 各拍回答不重复", "按每拍实际内容分别写")
        _, word_rows = table_rows(sec.get(f"{n} 人后大字", ""))
        word_head = table_rows(sec.get(f"{n} 人后大字", ""))[0]
        w, why = column(word_head, "词"), column(word_head, "理由")
        for item in placed_by_clip.get(n, []):
            zh = norm(item.get("zh", ""))
            spoken = window_text(subs, item.get("from_", 0) - 3, item.get("to", 0) + 0.5)
            g.check(zh and is_subsequence(zh, spoken), f"{n} 人后大字「{item.get('zh')}」来自该时段口播", "从这段台词里取判断词，或调整出现时间")
            row = next((x for x in word_rows if w is not None and norm(x[w]) == zh), None)
            g.check(row and why is not None and len(norm(row[why])) >= ANSWER_MIN_CHARS, f"{n} 人后大字「{item.get('zh')}」写了判断理由", "说明它为什么是判断词")


# ---------- 节奏 ----------

def static_runs(frames, size, limit):
    """连续静止段 [(起秒, 止秒)]，成片时间（已跳过开头标题）。"""
    runs, start = [], None
    for i, (a, b) in enumerate(zip(frames, frames[1:])):
        still = sum(abs(x - y) for x, y in zip(a, b)) / size < limit
        if still and start is None:
            start = i
        if not still and start is not None:
            runs.append((start, i))
            start = None
    if start is not None:
        runs.append((start, len(frames) - 1))
    return [(TITLE_SECONDS + a / RHYTHM_FPS, TITLE_SECONDS + b / RHYTHM_FPS) for a, b in runs]


def hold_reason_problem(reason, spoken):
    """静止理由是否具体：够长、引了这段字幕原话（这段有字幕时）、去掉引文和套话后还有自己的判断。返回问题或 None。"""
    text = norm(reason)
    if len(text) < HOLD_REASON_MIN:
        return f"理由不足 {HOLD_REASON_MIN} 字"
    own = text
    if len(spoken) >= HOLD_QUOTE_MIN:
        match = SequenceMatcher(None, text, spoken, autojunk=False).find_longest_match(0, len(text), 0, len(spoken))
        if match.size < HOLD_QUOTE_MIN:
            return f"没有引用这个时间段的字幕原话（至少连续 {HOLD_QUOTE_MIN} 字）"
        while match.size >= HOLD_QUOTE_MIN:
            own = own[:match.a] + own[match.a + match.size:]
            match = SequenceMatcher(None, own, spoken, autojunk=False).find_longest_match(0, len(own), 0, len(spoken))
    own = HOLD_GENERIC.sub("", own)
    if len(own) < HOLD_OWN_MIN:
        return "理由是套话，没说清这一段为什么该停住"
    return None


def check_static(g, n, runs, soft, subs, label=""):
    """静止不再是硬门槛：超过软阈值的每一段都要在 review.md「## 静止段」写针对这个时间段的理由，写了就只报警告。"""
    long_runs = [(a, b) for a, b in runs if b - a > soft]
    if not long_runs:
        g.check(True, f"{n} 包装没有超过软阈值 {soft:g}s 的静止段{label}")
        return
    review = g.path("_gate/review.md")
    head, rows = table_rows(sections(review.read_text(encoding="utf-8")).get("静止段", "")) if review.is_file() else ([], [])
    c, t, why = column(head, "切片"), column(head, "时间"), column(head, "理由")
    written = []
    for row in rows if None not in (c, t, why) else []:
        span = beat_time(row[t]) if len(row) > max(c, t, why) else None
        if span and row[c].strip().lower() == n:
            written.append((span, row[why]))
    reasons = [norm(r) for _, r in written]
    for a, b in long_runs:
        span = f"{a:g}-{b:g}"
        fix = (f"先判断这一段该不该动：该动就加动作或换图；该停住就在 _gate/review.md 的「## 静止段」表（切片 | 时间段 | 理由）加一行 | {n} | {span} | 理由 |，"
               f"理由要引这段字幕原话并说清为什么停住是对的")
        row = next((r for (x, y), r in written if abs(x - a) <= HOLD_RANGE_TOLERANCE and abs(y - b) <= HOLD_RANGE_TOLERANCE), None)
        if not g.check(row is not None, f"{n} 静止段 {span}s（{b - a:g}s，软阈值 {soft:g}s{label}）写了理由", fix):
            continue
        problem = hold_reason_problem(row, window_text(subs, a, b))
        if not g.check(problem is None and reasons.count(norm(row)) == 1, f"{n} 静止段 {span}s 的理由具体" + (f"（{problem or '和别的静止段理由重复'}）"), fix):
            continue
        g.warn(f"{n} 静止段 {span}s（{b - a:g}s）超过软阈值 {soft:g}s{label}，理由：{row.strip()}")


def rhythm_metrics(folder):
    names = sorted(Path(folder).glob("*.jpeg"))
    if not names:
        return None
    raw = _jpeg_seq_raw(folder, f"crop=iw:ih*630/1920:0:ih*110/1920,scale={RHYTHM_W}:{RHYTHM_H},format=gray")
    size = RHYTHM_W * RHYTHM_H
    frames = [raw[i:i + size] for i in range(0, len(raw) - size + 1, size)][int(TITLE_SECONDS * RHYTHM_FPS):]
    if len(frames) < 2:
        return {"present": 1.0, "crowded": 0.0, "static": 0.0, "runs": [], "samples": len(frames)}
    ink = [sum(x > INK_LEVEL for x in f) / size for f in frames]
    runs = static_runs(frames, size, STATIC_DIFF)
    return {"present": round(sum(i >= PRESENT_INK for i in ink) / len(ink), 3), "crowded": round(sum(i >= CROWD_INK for i in ink) / len(ink), 3),
            "static": max((b - a for a, b in runs), default=0.0), "runs": runs, "samples": len(frames)}


def check_rhythm(g, n, comp, subs):
    remotion = _node_bin(g.project, "remotion")
    if not g.check(remotion.exists(), f"{n} 能渲染包装层", f"运行 npm --prefix {g.project} install"):
        return
    tmp = g.path("_gate/rhythm_tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    try:
        r = _run_remotion_seq(g.project, remotion, comp, f"_gate/rhythm_tmp/{n}", FPS // RHYTHM_FPS, 0.25, props_json='{"overlayOnly":true}', timeout=3600)
        m = rhythm_metrics(tmp / n) if r.returncode == 0 else None
        if not g.check(m is not None, f"{n} 包装层渲染成功", "修掉渲染错误：" + (r.stderr or r.stdout).strip()[:200]):
            return
        check_static(g, n, m["runs"], BEHIND_STATIC_SOFT, subs)
        g.check(m["present"] >= PRESENT_MIN, f"{n} 包装出现占比 ≥{PRESENT_MIN}（现在 {m['present']}）", "补上半区母题和真图")
        g.check(m["crowded"] <= CROWD_MAX, f"{n} 过满帧占比 ≤{CROWD_MAX}（现在 {m['crowded']}）", "减少同屏元素，上方少字")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---------- 反模板 ----------

def code_tokens(code):
    return re.findall(r'"[^"\n]*"|[A-Za-z_]\w*|\d+\.?\d*|[^\s\w]', strip_comments(code))


def shingles(tokens):
    return {tuple(tokens[i:i + SHINGLE]) for i in range(max(0, len(tokens) - SHINGLE + 1))}


def check_originality(g, rel, source, subs):
    mine = shingles(code_tokens(source))
    refs = ([TEMPLATE_C1] if TEMPLATE_C1.exists() else []) + sorted(ROOT.glob("cases/*/src/C*.tsx"))
    worst, worst_name = 0.0, ""
    own_text = norm("".join(s[2] for s in subs))
    lines = g.path("_cut/lines.tsv")
    if lines.exists():
        own_text += norm(lines.read_text(encoding="utf-8"))
    mine_copy = set(re.findall(r"[一-鿿]{4,}", strip_comments(source)))
    reused = set()
    for ref in refs:
        code = ref.read_text(encoding="utf-8")
        other = shingles(code_tokens(code))
        common = len(mine & other)
        jac, contain = common / max(1, len(mine | other)), common / max(1, len(mine))
        if max(jac / SIM_JACCARD, contain / SIM_CONTAIN) > worst:
            worst, worst_name = max(jac / SIM_JACCARD, contain / SIM_CONTAIN), f"{ref.parent.parent.name}（Jaccard {jac:.2f}，被包含 {contain:.2f}）"
        if ref != TEMPLATE_C1:
            reused |= {x for x in mine_copy & set(re.findall(r"[一-鿿]{4,}", strip_comments(code))) if x not in own_text}
    g.check(worst < 1, f"{rel} 不是模板或案例的近似复制" + (f"：{worst_name}" if worst >= 1 else ""), "按这条台词重写分镜，不要改几个字照搬")
    g.check(not reused, f"{rel} 没有沿用案例文案" + (f"（{sorted(reused)[:3]}）" if reused else ""), "屏幕文字要来自这条内容")
    code = strip_comments(source)
    tags = Counter(t for t in re.findall(r"<([A-Z]\w*)", code) if t not in SCAFFOLD)
    recurring = any(v >= 2 for v in tags.values())
    specific = any(t not in GENERIC for t in tags)
    g.check(recurring and specific, f"{rel} 有本片专属且反复出现的母题", "写一个贴合这条内容的母题组件，并在不同台词处至少出现 2 次")


# ---------- 审片轮次 ----------

def src_digest(project):
    h = hashlib.sha256()
    if project_style(project) == PIP_STYLE:
        for f in sorted(p for p in (project / "src").rglob("*") if p.is_file() and p.suffix in (".ts", ".tsx", ".json", ".css")):
            h.update(f.relative_to(project).as_posix().encode("utf-8") + sha256(f).encode())
        return h.hexdigest()
    for f in sorted((project / "src").glob("*.ts*")):
        h.update(f.name.encode("utf-8") + sha256(f).encode())
    return h.hexdigest()


def current_sheets(project):
    if project_style(project) == PIP_STYLE:
        return sorted((project / "_work/qa").glob("sheet_*.jpg")) if (project / "_work/qa").is_dir() else []
    return sorted((project / "out/seq").glob("sheet_*.jpg")) if (project / "out/seq").is_dir() else []


def sheet_digest(sheets):
    h = hashlib.sha256()
    for f in sheets:
        h.update(f.name.encode("utf-8") + sha256(f).encode())
    return h.hexdigest()


def committed_rounds(project):
    rounds, n = [], 1
    while (project / f"_gate/rounds/round-{n}/round.json").is_file():
        rounds.append(json.loads((project / f"_gate/rounds/round-{n}/round.json").read_text(encoding="utf-8")))
        n += 1
    return rounds


def stamp_code(sheet, code, out, sheet_w=SHEET_W, sheet_h=SHEET_H):
    """把两位视觉码烧进联系表副本的随机位置：读不出图就过不了这一轮。"""
    scale, rows = 10, []
    glyphs = [DIGITS[int(c)].split() for c in code]
    for y in range(7):
        rows.append("0".join(g[y] for g in glyphs))
    w, h = len(rows[0]) * scale + 40, 7 * scale + 40
    pixels = bytearray(b"\x00" * (w * h))
    for y, row in enumerate(rows):
        for x, c in enumerate(row):
            if c == "1":
                for yy in range(20 + y * scale, 20 + (y + 1) * scale):
                    pixels[20 + x * scale + yy * w:20 + (x + 1) * scale + yy * w] = b"\xff" * scale
    badge = out.with_suffix(".pgm")
    badge.write_bytes(f"P5\n{w} {h}\n255\n".encode() + bytes(pixels))
    rng = secrets.SystemRandom()
    x, y = rng.randrange(0, sheet_w - w), rng.randrange(0, sheet_h - h)
    r = run(["ffmpeg", "-v", "error", "-y", "-i", sheet, "-i", badge, "-filter_complex", f"overlay={x}:{y}", "-q:v", "3", out], 60)
    badge.unlink(missing_ok=True)
    return r.returncode == 0


def build_compare(project, case, out):
    """本片和所选案例各取 6 帧并排。案例没有原片，用 prepare_case 的占位口播渲染。"""
    frames = sorted(p for d in (project / "out/seq").iterdir() if d.is_dir() for p in d.glob("*.jpeg"))
    if not frames:
        return "没有 review.sh 渲染的帧"
    tmp = project / "_gate/case_tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    try:
        tmp.mkdir(parents=True)
        shutil.copy2(ROOT / "cases/prepare_case.py", tmp / "prepare_case.py")
        shutil.copytree(ROOT / "cases" / case, tmp / "case", ignore=shutil.ignore_patterns("node_modules", "out"))
        r = run([sys.executable, "prepare_case.py", "case"], 600, cwd=tmp)
        if r.returncode:
            return "案例占位文件生成失败：" + r.stderr.strip()[-160:]
        _link_dir(tmp / "case/node_modules", project / "node_modules")
        root = (tmp / "case/src/Root.tsx").read_text(encoding="utf-8")
        data = (tmp / "case/src/data.ts").read_text(encoding="utf-8")
        comp = re.search(r'id="(C\d+-[^"]+)"', root)
        dur = re.search(r"C\d+_DUR = ([\d.]+)", data)
        if not comp or not dur:
            return "案例没有 Composition 或时长"
        nth = max(1, int(float(dur.group(1)) * FPS / 6))
        r = _run_remotion_seq(tmp / "case", _node_bin(tmp / "case", "remotion"), comp.group(1), "rf_frames", nth, 0.3, timeout=1800)
        theirs = sorted((tmp / "case/rf_frames").glob("*.jpeg"))
        if r.returncode or not theirs:
            return "案例渲染失败：" + (r.stderr or r.stdout).strip()[:160]
        return tile_compare(frames, theirs, out)
    finally:
        _unlink_dir(tmp / "case/node_modules")
        shutil.rmtree(tmp, ignore_errors=True)


def tile_compare(frames, theirs, out):
    pick = lambda items: [items[int(i * len(items) / 6)] for i in range(6)]
    chosen = pick(frames) + pick(theirs)
    args = ["ffmpeg", "-v", "error", "-y"]
    for f in chosen:
        args += ["-i", f]
    chains = "".join(f"[{i}:v]scale=270:480,setsar=1[v{i}];" for i in range(12))
    chains += "".join(f"[v{i}]" for i in range(6)) + "hstack=6[a];" + "".join(f"[v{i}]" for i in range(6, 12)) + "hstack=6[b];[a][b]vstack[out]"
    r = run(args + ["-filter_complex", chains, "-map", "[out]", "-frames:v", "1", "-q:v", "3", out], 120)
    return None if r.returncode == 0 else "拼图失败：" + r.stderr.strip()[:160]


def link_tree(src, dst, skip=()):
    """用硬链接铺一份目录（同盘不占空间），跨盘时退回复制。"""
    for f in src.rglob("*"):
        rel = f.relative_to(src)
        if rel.as_posix() in skip or not f.is_file():
            continue
        target = dst / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.link(f.resolve(), target)
        except OSError:
            shutil.copy2(f, target)


def placeholder_aroll(path, frames):
    return run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x3a3f4a:s=270x480:r=30", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
                "-frames:v", frames, "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", path], 300)


def build_compare_pip(project, case, out):
    """本片 QA 帧和圆窗案例各取 6 帧并排。案例没有原片，口播用纯色占位。"""
    frames = sorted((project / "_work/qa").glob("[0-9]*.jpg"))
    if not frames:
        return "没有 qa.mjs 渲染的帧"
    source = PIP_CASES / case
    tmp = project / "_gate/case_tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    try:
        tmp.mkdir(parents=True)
        shutil.copytree(source, tmp / "case", ignore=shutil.ignore_patterns("node_modules", "out", "aroll.mp4"))
        count = pip_config_frames(tmp / "case")
        if not count:
            return "案例 config.ts 没有 DURATION_FRAMES"
        public = tmp / "case/public"
        link_tree(PIP_PACK / "assets/sfx", public / "sfx")
        (public / "fonts").mkdir(parents=True, exist_ok=True)
        shutil.copy2(PIP_PACK / "assets/fonts/Cherolina.otf", public / "fonts/Cherolina.otf")
        if placeholder_aroll(public / "aroll.mp4", count).returncode:
            return "案例占位口播生成失败"
        _link_dir(tmp / "case/node_modules", project / "node_modules")
        nth = max(1, count // 6)
        r = _run_remotion_seq(tmp / "case", _node_bin(tmp / "case", "remotion"), "Main", "rf_frames", nth, 0.3, timeout=1800)
        theirs = sorted((tmp / "case/rf_frames").glob("*.jpeg"))
        if r.returncode or len(theirs) < 6:
            return "案例渲染失败：" + (r.stderr or r.stdout).strip()[:160]
        return tile_compare(frames, theirs, out)
    finally:
        _unlink_dir(tmp / "case/node_modules")
        shutil.rmtree(tmp, ignore_errors=True)


def round_begin(project, final):
    g = Gate(project, "package")
    _, stamps = check_chain(g)
    if stamps is None:
        return 1
    sheets = current_sheets(project)
    is_pip = project_style(project) == PIP_STYLE
    tool = "qa.mjs" if is_pip else "review.sh"
    if not g.check(bool(sheets), f"有 {tool} 生成的联系表", "先运行 node qa.mjs range 0 <片长秒> 2" if is_pip else "先运行 review.sh"):
        return 1
    rounds = committed_rounds(project)
    n = len(rounds) + 1
    src, sheet = src_digest(project), sheet_digest(sheets)
    if rounds:
        g.check(src != rounds[-1]["src"], f"第 {n} 轮的 src 相对上一轮有改动", "按上一轮缺陷改代码")
        g.check(sheet != rounds[-1]["sheets"], f"第 {n} 轮的联系表是新渲染的", "改完重跑 review.sh")
    if final:
        g.check(n >= MIN_ROUNDS, f"最终轮至少是第 {MIN_ROUNDS} 轮（现在第 {n} 轮）", "先完成一轮找缺陷和修改")
    challenge = project / "_gate/receipts/package.challenge.json"
    case = json.loads(challenge.read_text(encoding="utf-8")).get("case") if challenge.exists() else None
    if final:
        g.check(bool(case), "已通过 package 回执选定对照案例", f"运行 python3 tools/gate.py receipt {project} package --case <案例>")
    if g.failed:
        return 1
    folder = project / f"_gate/rounds/round-{n}"
    shutil.rmtree(folder, ignore_errors=True)
    (folder / "look").mkdir(parents=True)
    codes = {}
    for s in sheets:
        code = f"{secrets.randbelow(100):02d}"
        if not g.check(stamp_code(s, code, folder / "look" / s.name, *((PIP_SHEET_W, PIP_SHEET_H) if is_pip else (SHEET_W, SHEET_H))), f"生成看图材料：{s.name}", "检查 ffmpeg"):
            return 1
        salt = secrets.token_hex(8)
        codes[s.name] = {"salt": salt, "sha256": hashlib.sha256((salt + code).encode()).hexdigest()}
    if final:
        err = (build_compare_pip if is_pip else build_compare)(project, case, folder / "compare.jpg")
        if not g.check(err is None, f"生成与案例 {case} 的并排对比", err or ""):
            return 1
    (folder / "open.json").write_text(json.dumps({"n": n, "final": final, "case": case, "src": src, "sheets": sheet, "codes": codes}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"✅ 第 {n} 轮已开。用能看图的工具逐张打开 {folder / 'look'}" + ("，再看 compare.jpg（上排本片，下排案例）" if final else ""))
    print(f"写 {folder / 'round.md'}：看图工具：<工具名> / ## 视觉码（- sheet_c1_0.jpg=两位数）/ ## 缺陷（表头 时间 | 帧 | 问题 | 修复）" + (" / ## 对比（版式 字号 密度 动效 画质 字幕安全 各一行）" if final else ""))
    print("没有看图工具就停下告诉使用者，不要继续。")
    return 0


def round_commit(project):
    g = Gate(project, "package")
    is_pip = project_style(project) == PIP_STYLE
    rounds = committed_rounds(project)
    n = len(rounds) + 1
    folder = project / f"_gate/rounds/round-{n}"
    if not g.check((folder / "open.json").is_file(), f"第 {n} 轮已开始", f"运行 python3 tools/gate.py round {project} begin"):
        return 1
    state = json.loads((folder / "open.json").read_text(encoding="utf-8"))
    md = folder / "round.md"
    if not g.check(md.is_file(), "round.md 已写", "按 begin 的提示写"):
        return 1
    text = md.read_text(encoding="utf-8")
    g.check(not PLACEHOLDER.search(text), "round.md 没有占位内容", "写真实看到的问题")
    tool = re.search(r"看图工具[:：]\s*(.+)", text)
    name = tool.group(1).strip() if tool else ""
    if not g.check(name and not re.fullmatch(r"(无|没有|none|n/?a)", name, re.I), "声明了能看图的工具", "没有看图工具：停下告诉使用者，这一步不能通过"):
        return 1
    sheets = current_sheets(project)
    g.check(src_digest(project) == state["src"] and sheet_digest(sheets) == state["sheets"], "开轮后 src 和联系表没变", "重新运行 round begin")
    sec = sections(text)
    answers = dict(re.findall(r"(sheet_\S+?\.jpg)\s*=\s*(\d{2})", sec.get("视觉码", "")))
    for sheet, c in state["codes"].items():
        said = answers.get(sheet, "")
        g.check(hashlib.sha256((c["salt"] + said).encode()).hexdigest() == c["sha256"], f"读对 {sheet} 的视觉码", "用看图工具打开 look/ 里这张图；看不了图就停下告诉使用者")
    head, rows = table_rows(sec.get("缺陷", ""))
    cols = [column(head, x) for x in ("时间", "帧", "问题", "修复")]
    defects = []
    if g.check(None not in cols, "缺陷表头完整", "表头：时间 | 帧 | 问题 | 修复"):
        t, fr, issue, fixed = cols
        for row in rows:
            try:
                sec_at = float(row[t].rstrip("s"))
            except ValueError:
                sec_at = None
            frame = project / row[fr].strip("` ")
            number = re.findall(r"(\d+)\.jpe?g$", row[fr].strip("` "))
            frame_sec = (int(number[-1]) / FPS if is_pip else int(number[-1])) if number else None
            near = sec_at is not None and frame_sec is not None and abs(frame_sec - sec_at) <= 1
            ok = near and frame.is_file() and len(norm(row[issue])) >= 4 and len(norm(row[fixed])) >= 2
            g.check(ok, f"缺陷有效：{row[t]} {row[fr]}", "时间要对应 _work/qa/ 里的帧，并写具体问题和修复" if is_pip else "时间要对应 out/seq/<id>/ 里的帧，并写具体问题和修复")
            defects.append(norm(row[issue]))
        g.check(len(set(defects)) == len(defects), "缺陷不重复", "每条写不同的问题")
    if n == 1:
        g.check(len(defects) >= 1, "第一轮至少找出 1 个缺陷", "认真看图；第一轮不能声称零缺陷")
    if state["final"]:
        g.check((folder / "compare.jpg").is_file(), "有并排对比图", "运行 round begin --final")
        notes = []
        for label in COMPARE_LABELS:
            m = re.search(rf"{label}[:：]\s*(.+)", sec.get("对比", ""))
            note = norm(m.group(1)) if m else ""
            g.check(len(note) >= REVIEW_MIN_CHARS, f"对比写了{label}", "逐项写本片和案例的具体差异")
            notes.append(note)
        g.check(len(set(notes)) == len(notes), "六项对比互不重复", "按各项分别写")
    if g.failed:
        print(f"❌ 第 {n} 轮未提交：{g.failed} 项失败")
        return 1
    if rows:
        (folder / "frames").mkdir(exist_ok=True)
        for row in rows:
            frame = project / row[cols[1]].strip("` ")
            shutil.copy2(frame, folder / "frames" / f"{frame.parent.name}_{frame.name}")
    record = {"n": n, "final": state["final"], "case": state["case"], "src": state["src"], "sheets": state["sheets"], "defects": len(defects), "tool": name, "md": sha256(md),
              "compare": sha256(folder / "compare.jpg") if state["final"] else None}
    (folder / "round.json").write_text(json.dumps(record, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"✅ 第 {n} 轮已提交：{len(defects)} 个缺陷")
    return 0


def check_rounds(g):
    fix = f"用 python3 tools/gate.py round {g.project} begin/commit 完成至少 {MIN_ROUNDS} 轮，最后一轮加 --final"
    rounds = committed_rounds(g.project)
    if not g.check(len(rounds) >= MIN_ROUNDS, f"审片至少 {MIN_ROUNDS} 轮（现在 {len(rounds)}）", fix):
        return
    g.check(rounds[0]["defects"] >= 1, "第一轮找出了缺陷", fix)
    for a, b in zip(rounds, rounds[1:]):
        g.check(a["src"] != b["src"] and a["sheets"] != b["sheets"], f"第 {b['n']} 轮确实改了 src 并重出联系表", fix)
    for r in rounds:
        folder = g.path(f"_gate/rounds/round-{r['n']}")
        md = folder / "round.md"
        g.check(md.is_file() and sha256(md) == r["md"], f"第 {r['n']} 轮记录未被改动", "不要改已提交的轮次")
        g.files.add((folder / "round.json").relative_to(g.project).as_posix())
        if md.is_file():
            g.files.add(md.relative_to(g.project).as_posix())
    last = rounds[-1]
    g.check(last["final"], "最后一轮是 --final", fix)
    compare = g.path(f"_gate/rounds/round-{last['n']}/compare.jpg")
    if g.check(compare.is_file() and last["compare"] == sha256(compare), "最后一轮的并排对比图有效", fix):
        g.files.add(compare.relative_to(g.project).as_posix())
    g.check(last["src"] == src_digest(g.project), "最后一轮审的就是当前 src", "改过代码要再审一轮")
    g.check(last["sheets"] == sheet_digest(current_sheets(g.project)), "最后一轮审的就是当前联系表", "重出联系表后要再审一轮")


# ---------- 圆窗关系图 package ----------

def pip_config_frames(project):
    path = project / "src/config.ts"
    m = re.search(r"DURATION_FRAMES = (\d+)", path.read_text(encoding="utf-8")) if path.is_file() else None
    return int(m.group(1)) if m else None


def pip_track(code):
    """解析 ARoll.tsx 的 AROLL_TRACK，返回 [(秒, 形态)]。"""
    m = re.search(r"AROLL_TRACK\b[^=]*=\s*\[(.*?)\n\];", strip_comments(code), re.S)
    return [(float(a), b) for a, b in re.findall(r"\[\s*([\d.]+)\s*,\s*\"(\w+)\"\s*\]", m.group(1))] if m else []


def pip_spans(track, dur):
    ends = [t for t, _ in track[1:]] + [dur]
    return [(t, min(end, dur), mode) for (t, mode), end in zip(track, ends) if t < dur]


def pip_scene_files(project):
    return sorted((project / "src/scenes").glob("*.tsx")) if (project / "src/scenes").is_dir() else []


def pip_layout_problems(track, dur, scene_code):
    """圆窗或演讲版式的结构规则。返回 (版式, 问题列表)；案例标定测试直接调用。"""
    spans = pip_spans(track, dur)
    problems = []
    if not spans or spans[0][0] != 0 or any(m not in PIP_MODES for _, _, m in spans):
        return "board", ["AROLL_TRACK 要从 0 秒开始，形态只能是 FULL、PIP、BACK"]
    windows = [(a, b) for a, b, m in spans if m == "PIP"]
    layout = "board" if windows else "speech"
    back = sum(b - a for a, b, m in spans if m == "BACK")
    if dur and (dur - back) / dur < PIP_FACE_MIN:
        problems.append(f"人脸（FULL+PIP）占比 {(dur - back) / dur:.2f}，低于 2/3")
    longest = max((b - a for a, b in windows), default=0)
    if longest > PIP_RUN_MAX:
        problems.append(f"单段圆窗 {longest:.1f}s，超过 {PIP_RUN_MAX:.0f}s")
    code = strip_comments(scene_code)
    tags = Counter(re.findall(r"<([A-Z]\w*)", code))
    events = [float(x) for x in re.findall(r"\b(?:at|from)=\{\s*([\d.]+)\s*\}", code)]
    if windows:
        if not PIP_RELATION_TAGS & set(tags):
            problems.append("圆窗段没有关系图或居中大图部件（" + "、".join(sorted(PIP_RELATION_TAGS)) + "）")
        empty = [f"{a:g}-{b:g}" for a, b in windows if not any(a - 0.5 <= t < b for t in events)]
        if empty:
            problems.append("这些圆窗段没有画面事件：" + "、".join(empty))
    elif len(PIP_SPEECH_TAGS & set(tags)) < PIP_SPEECH_MIN_TAGS:
        problems.append(f"没有圆窗时，演讲叠加部件至少 {PIP_SPEECH_MIN_TAGS} 种")
    return layout, problems


def check_pip_input(g, cut_subs, edl):
    r = run([sys.executable, PIP_CHECK_INPUT, g.project], 180)
    said = (r.stdout + r.stderr).strip().splitlines()
    ok = g.check(r.returncode == 0, "输入契约通过 check_input.py" + (f"（{said[-1]}）" if said and r.returncode else ""), "运行 rc_finalize.py <工程> c1 --target pip，然后 new_project.sh <工程> --adopt")
    for rel in ("public/aroll.mp4", "_work/tokens.txt", "_work/subtitles.json"):
        if g.path(rel).is_file():
            g.files.add(rel)
    if not ok:
        return None
    rows = json.loads(g.path("_work/subtitles.json").read_text(encoding="utf-8"))
    filled = [bool(str(r.get("en", "")).strip()) for r in rows]
    g.check(all(filled) or not any(filled), f"圆窗英文字幕要么每条都有，要么都不写（现在 {sum(filled)}/{len(rows)}）",
            "中文改过的行英文会被 rc_finalize 清空：对着当前中文逐行重翻 _work/subtitles.json 的 en")
    if all(filled):
        check_glossary_en(g, "main", [r["zh"] for r in rows], [str(r["en"]) for r in rows])
    same = [r["zh"] for r in rows] == [s[2] for s in cut_subs] and all(abs(r["start"] - s[0]) < 0.002 and abs(r["end"] - s[1]) < 0.002 for r, s in zip(rows, cut_subs))
    g.check(same, "圆窗字幕与确认版气口一致", "重跑 rc_finalize.py --target pip；改字要回到 script.txt")
    words = g.path("_cut/words_out.json")
    if words.is_file():
        want = [f"{w}|{t}" for w, t in json.loads(words.read_text(encoding="utf-8"))]
        have = [x.strip() for x in g.path("_work/tokens.txt").read_text(encoding="utf-8").splitlines() if x.strip()]
        g.check(want == have, "tokens.txt 与确认版逐词时间一致", "重跑 rc_finalize.py --target pip")
    count = run(["ffprobe", "-v", "error", "-count_packets", "-select_streams", "v:0", "-show_entries", "stream=nb_read_packets", "-of", "csv=p=0", g.path("public/aroll.mp4")], 300).stdout.strip().split(",")[0]
    frames = pip_config_frames(g.project)
    g.check(count.isdigit() and int(count) == frames == edl.get("frames"), f"口播帧数 = config = EDL（{count}/{frames}/{edl.get('frames')}）", "new_project.sh <工程> --adopt 同步 DURATION_FRAMES；口播要来自当前 EDL")
    lufs, peak = measure_loudness(g.path("public/aroll.mp4"))
    g.check(lufs is not None and LUFS_MIN <= lufs <= LUFS_MAX, f"口播响度 {LUFS_MIN} 到 {LUFS_MAX} LUFS（现在 {lufs}）", "重跑 rc_cut.py、rc_finalize.py")
    g.check(peak is not None and peak <= PIP_TP_MAX, f"口播真峰值 ≤{PIP_TP_MAX} dBTP（现在 {peak}）", "重跑 rc_cut.py、rc_finalize.py")
    return rows


def check_pip_originality(g, scene_code, subs):
    mine = shingles(code_tokens(scene_code))
    refs = {"模板示例": (PIP_TEMPLATE / "src/scenes/Example.tsx").read_text(encoding="utf-8")} if (PIP_TEMPLATE / "src/scenes/Example.tsx").is_file() else {}
    for case in sorted(PIP_CASES.glob("0*")):
        refs[case.name] = "\n".join(f.read_text(encoding="utf-8") for f in sorted((case / "src/scenes").glob("*.tsx")))
    own_text = norm("".join(s["zh"] for s in subs))
    if g.path("_cut/lines.tsv").exists():
        own_text += norm(g.path("_cut/lines.tsv").read_text(encoding="utf-8"))
    mine_copy = set(re.findall(r"[一-鿿]{4,}", strip_comments(scene_code)))
    worst, worst_name, reused = 0.0, "", set()
    for name, code in refs.items():
        other = shingles(code_tokens(code))
        common = len(mine & other)
        jac, contain = common / max(1, len(mine | other)), common / max(1, len(mine))
        score = max(jac / SIM_JACCARD, contain / SIM_CONTAIN)
        if score > worst:
            worst, worst_name = score, f"{name}（Jaccard {jac:.2f}，被包含 {contain:.2f}）"
        if name != "模板示例":
            reused |= {x for x in mine_copy & set(re.findall(r"[一-鿿]{4,}", strip_comments(code))) if x not in own_text}
    g.check(worst < 1, "src/scenes 不是模板或案例的近似复制" + (f"：{worst_name}" if worst >= 1 else ""), "按这条台词重写镜头，不要改几个字照搬")
    g.check(not reused, "src/scenes 没有沿用案例文案" + (f"（{sorted(reused)[:3]}）" if reused else ""), "屏幕文字要来自这条内容")


def check_pip_storyboard(g, subs, track, dur):
    fix = "写 _gate/storyboard.md：## 分镜 下放表格（时间 | 口播 | 形态 | 画面 | 母题 | 画面比耳朵多给了什么），形态写 FULL、PIP 或 BACK"
    p = g.need("_gate/storyboard.md", fix)
    if not p:
        return
    text = p.read_text(encoding="utf-8")
    g.check(not PLACEHOLDER.search(text), "分镜没有占位内容", fix)
    head, rows = table_rows(sections(text).get("分镜", ""))
    cols = [column(head, x) for x in ("时间", "口播", "形态", "画面", "母题", "多给")]
    if not g.check(None not in cols, "分镜表头完整", fix):
        return
    t, say, mode, vis, motif, gain = cols
    need = max(BEAT_MIN, math.ceil(dur / BEAT_SECONDS))
    g.check(len(rows) >= need, f"分镜 ≥{need} 拍（现在 {len(rows)}）", "按台词补全分镜")
    sub_rows = [[s["start"], s["end"], s["zh"]] for s in subs]
    spans = pip_spans(track, dur)
    answers, motifs, bad_time, offbeat, repeat, empty, wrong_mode = [], [], [], [], [], [], []
    for row in rows:
        span = beat_time(row[t])
        if not span or span[0] >= span[1] or span[1] > dur + 0.5:
            bad_time.append(row[t])
            continue
        spoken, visual, answer = norm(row[say]), norm(row[vis]), norm(row[gain])
        if not spoken or spoken not in window_text(sub_rows, span[0] - 1, span[1] + 1):
            offbeat.append(row[t])
        if not visual or spoken in visual or SequenceMatcher(None, spoken, visual, autojunk=False).ratio() >= VISUAL_REPEAT_RATIO:
            repeat.append(row[t])
        if len(answer) < ANSWER_MIN_CHARS or SequenceMatcher(None, spoken, answer, autojunk=False).ratio() >= VISUAL_REPEAT_RATIO:
            empty.append(row[t])
        mid = (span[0] + span[1]) / 2
        actual = next((m for a, b, m in spans if a <= mid < b), None)
        if row[mode].strip().upper() != actual:
            wrong_mode.append(f"{row[t]} 写 {row[mode]}，实际 {actual}")
        answers.append(answer)
        motifs.append(norm(row[motif]))
    g.check(not bad_time, "分镜时间有效" + (f"（{bad_time[:3]}）" if bad_time else ""), "时间写成 12.0-15.5，且不超过片长")
    g.check(not offbeat, "每拍口播对得上该时段字幕" + (f"（{offbeat[:3]}）" if offbeat else ""), "从该时段字幕逐字引用")
    g.check(not repeat, "画面不是字幕复述" + (f"（{repeat[:3]}）" if repeat else ""), "写观众看到的东西，不要把台词再打一遍")
    g.check(not empty, "每拍回答了画面多给什么" + (f"（{empty[:3]}）" if empty else ""), "写清耳朵听不到、画面补上的信息")
    g.check(len(set(answers)) == len(answers), "各拍回答不重复", "按每拍实际内容分别写")
    g.check(not wrong_mode, "分镜形态和 AROLL_TRACK 一致" + (f"（{wrong_mode[:2]}）" if wrong_mode else ""), "分镜和 ARoll.tsx 要写同一套形态")
    used = Counter(x for x in motifs if x and x not in ("无", "none"))
    g.check(any(v >= 2 for v in used.values()), "有贯穿至少 2 拍的母题", "在母题列写本片反复出现的画面，第一次出现和回收都要写")


def check_pip_qa(g, dur, sources):
    fix = f"在工程里运行 node qa.mjs range 0 {max(0, math.floor(dur))} {PIP_QA_STEP:g}，看 _work/qa/sheet_*.jpg"
    project_qa, pack_qa = g.path("qa.mjs"), PIP_TEMPLATE / "qa.mjs"
    g.check(project_qa.is_file() and pack_qa.is_file() and sha256(project_qa) == sha256(pack_qa), "qa.mjs 与风格包一致", f"恢复：cp {pack_qa} {project_qa}")
    manifest = g.load_json("_work/qa/manifest.json", fix)
    sheets = current_sheets(g.project)
    if not manifest:
        return sheets
    frames = sorted(manifest.get("frames", [])) if isinstance(manifest.get("frames"), list) else []
    step = PIP_QA_STEP * FPS
    total = math.floor(dur * FPS)
    covered = bool(frames) and frames[0] <= step and total - 1 - frames[-1] <= step and all(b - a <= step for a, b in zip(frames, frames[1:]))
    g.check(covered, f"QA 帧覆盖全片、间隔 ≤{PIP_QA_STEP:g}s（{len(frames)} 帧）", fix)
    missing = [f for f in frames if not g.path(f"_work/qa/{f:05d}.jpg").is_file()]
    g.check(not missing, "manifest 列的 QA 帧都在" + (f"（缺 {missing[:3]}）" if missing else ""), fix)
    want = math.ceil(len(frames) / PIP_SHEET_CELLS)
    g.check(want > 0 and len(sheets) == want, f"QA 联系表数量正确（{len(sheets)}/{want}）", fix)
    newest_src = max((mtime(g.path(s)) for s in sources if g.path(s).exists()), default=0)
    for s in sheets:
        g.files.add(s.relative_to(g.project).as_posix())
        g.check(mtime(s) > newest_src, f"{s.name} 比 src 和包装数据新", "代码改过，重跑 qa.mjs 并重新看图")
        size, contrast = image_info(s)
        g.check(size == (PIP_SHEET_W, PIP_SHEET_H) and contrast >= SHEET_MIN_CONTRAST, f"{s.name} 是真实联系表（尺寸 {size}，亮度范围 {contrast}）", "只能用 qa.mjs 生成，不能放假图")
    return sheets


def pip_rhythm_metrics(folder):
    names = sorted(Path(folder).glob("*.jpeg"))
    if not names:
        return None
    raw = _jpeg_seq_raw(folder, f"crop=iw:ih*740/1920:0:ih*660/1920,scale={RHYTHM_W}:{RHYTHM_H},format=gray")
    size = RHYTHM_W * RHYTHM_H
    frames = [raw[i:i + size] for i in range(0, len(raw) - size + 1, size)][int(TITLE_SECONDS * RHYTHM_FPS):]
    if len(frames) < 2:
        return {"present": 1.0, "crowded": 0.0, "static": 0.0, "runs": [], "samples": len(frames)}
    ink = [sum(x > PIP_INK_LEVEL for x in f) / size for f in frames]
    runs = static_runs(frames, size, PIP_RHYTHM_DIFF)
    return {"present": round(sum(i >= PRESENT_INK for i in ink) / len(ink), 3), "crowded": round(sum(i >= CROWD_INK for i in ink) / len(ink), 3),
            "static": max((b - a for a, b in runs), default=0.0), "runs": runs, "samples": len(frames)}


def check_pip_rhythm(g, layout, subs):
    remotion = _node_bin(g.project, "remotion")
    if not g.check(remotion.exists(), "能渲染包装层", f"运行 npm --prefix {g.project} install"):
        return
    tmp = g.path("_gate/rhythm_tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    try:
        public = tmp / "public"
        link_tree(g.path("public"), public, skip={"aroll.mp4"} | {f.name for f in g.path("public").glob("cut_*")})
        made = placeholder_aroll(public / "aroll.mp4", pip_config_frames(g.project))
        if not g.check(made.returncode == 0, "生成节奏测量用的占位口播", made.stderr.strip()[:160]):
            return
        r = _run_remotion_seq(g.project, remotion, "Main", "_gate/rhythm_tmp/main", FPS // RHYTHM_FPS, 0.25, public_dir="_gate/rhythm_tmp/public", timeout=3600)
        m = pip_rhythm_metrics(tmp / "main") if r.returncode == 0 else None
        if not g.check(m is not None, "包装层渲染成功", "修掉渲染错误：" + (r.stderr or r.stdout).strip()[:200]):
            return
        soft = PIP_STATIC_SOFT_BOARD if layout == "board" else PIP_STATIC_SOFT_SPEECH
        check_static(g, "main", m["runs"], soft, [[s["start"], s["end"], s["zh"]] for s in subs or []], f"，{layout}")
        g.check(m["present"] >= PIP_PRESENT_MIN, f"包装出现占比 ≥{PIP_PRESENT_MIN}（现在 {m['present']}）", "补 B-roll 区的图、关系图或重点字")
        g.check(m["crowded"] <= PIP_CROWD_MAX, f"过满帧占比 ≤{PIP_CROWD_MAX}（现在 {m['crowded']}）", "减少同屏元素")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def stage_package_pip(g):
    check_receipt(g)
    edl = json.loads(g.path("_cut/edl.json").read_text(encoding="utf-8"))
    cut_subs = json.loads(g.path("_cut/subs.json").read_text(encoding="utf-8"))
    subs = check_pip_input(g, cut_subs, edl)
    frames = pip_config_frames(g.project)
    if not g.check(bool(frames), "config.ts 有 DURATION_FRAMES", "用 new_project.sh 建工程"):
        return
    dur = frames / FPS
    root_path = g.need("src/Root.tsx", "工程缺 Root.tsx")
    if root_path:
        g.check('id="Main"' in root_path.read_text(encoding="utf-8"), "Root 有 Main", "保留模板的 Main Composition")
    title = g.load_json("src/title.json", "new_project.sh --title 或手写 src/title.json") or {}
    g.check(bool(norm(title.get("l1", ""))) and bool(norm(title.get("l2", ""))), "开头标题两行都写了", "src/title.json 写 l1、l2、en")
    main = g.need("src/Main.tsx", "工程缺 Main.tsx")
    main_code = strip_comments(main.read_text(encoding="utf-8")) if main else ""
    scenes = [f for f in pip_scene_files(g.project) if f.name != "Example.tsx"]
    g.check(bool(scenes), "src/scenes 有本片镜头", "按分镜写 src/scenes/ChN.tsx，删掉 Example.tsx")
    g.check("Example" not in main_code and not g.path("src/scenes/Example.tsx").exists(), "模板示例已删除", "删掉 Example.tsx 和 Main.tsx 里的引用")
    unmounted = [f.stem for f in scenes if not re.search(rf"\./scenes/{re.escape(f.stem)}\b", main_code)]
    g.check(not unmounted, "全部镜头都挂到 Main.tsx" + (f"（没挂：{unmounted}）" if unmounted else ""), "在 Main.tsx import 并渲染这些场景")
    scene_code = "\n".join(f.read_text(encoding="utf-8") for f in scenes)
    aroll_path = g.need("src/ARoll.tsx", "工程缺 ARoll.tsx")
    track = pip_track(aroll_path.read_text(encoding="utf-8")) if aroll_path else []
    template_track = pip_track((PIP_TEMPLATE / "src/ARoll.tsx").read_text(encoding="utf-8")) if (PIP_TEMPLATE / "src/ARoll.tsx").is_file() else None
    g.check(bool(track) and track != template_track, "AROLL_TRACK 已按本片重写", "按分镜重写 src/ARoll.tsx 的 AROLL_TRACK 和 ZOOM")
    layout, problems = pip_layout_problems(track, dur, scene_code)
    g.check(not problems, f"圆窗/关系图结构有效（{layout}）" + (f"：{'；'.join(problems)}" if problems else ""), "按 SKILL.md 的版式规则修改")
    if subs:
        check_pip_originality(g, scene_code, subs)
        check_pip_storyboard(g, subs, track, dur)
    for f in sorted(p for p in g.path("src").rglob("*") if p.is_file() and p.suffix in (".ts", ".tsx", ".json", ".css")):
        g.files.add(f.relative_to(g.project).as_posix())
    tsc = _node_bin(g.project, "tsc")
    if g.check(tsc.exists(), "工程已安装 TypeScript", f"运行 npm --prefix {g.project} install"):
        r = run([tsc, "--noEmit", "-p", g.project], 300, cwd=g.project)
        tail = "\n".join((r.stdout + r.stderr).strip().splitlines()[:8])
        g.check(r.returncode == 0, "tsc 通过", f"修掉这些类型错误：\n{tail}")
    r = run([sys.executable, PIP_FONT_CHECK, g.project, "--check"], 180, cwd=ROOT)
    said = (r.stdout + r.stderr).strip().splitlines()
    g.check(r.returncode == 0, "font_check.py 字体子集齐全" + (f"（{said[-1]}）" if said and r.returncode else ""), f"在工程里运行 ./scripts_subset.sh；字体本身没有的字要换词")
    for name in ("houzun.woff2", "sub_cn.woff2", "Cherolina.otf"):
        if g.path(f"public/fonts/{name}").is_file():
            g.files.add(f"public/fonts/{name}")
    sources = sorted(s for s in g.files if s.startswith("src/") or s.startswith("_work/subtitles") or s.startswith("public/fonts/"))
    sheets = check_pip_qa(g, dur, sources)
    check_review_notes(g, sheets, "用能看图的工具逐张看 _work/qa/sheet_*.jpg，再写 _gate/review.md（每张：### sheet_00.jpg / 检查：… / 修复：…）。看不了图就停下告诉使用者")
    check_pip_rhythm(g, layout, subs)
    check_rounds(g)


# ---------- 汇报 ----------

UNVERIFIED = [
    "内容判断：选题好不好、开头抓不抓人、判断词准不准，闸门只核对写了依据，不能代替人看",
    "审美：版式、动效、节奏好不好看，闸门只量包装占比和过满程度；静止段超过软阈值只核对写了针对该时间段的理由，停得对不对要人判断",
    "刀口听感：rc_qa 只查文字和波峰，要有人戴耳机听",
    "同音字、人名、数字是否正确：闸门只核对术语表错词和 proofread.md 的登记，没登记的错字查不出来",
    "英文字幕译得对不对：闸门只核对逐行对应当前中文和术语表译法",
    "确认文件里的原话是否真由使用者说出，脚本无法核实来源",
    "看图：视觉码只证明图被读取过，不证明认真审过",
]


def cmd_report(project):
    lines = [f"# 闸门汇报：{project.name}", "", "> 由 tools/gate.py report 生成，这是唯一允许的完工汇报。", "", "| 阶段 | 结果 | 说明 |", "|---|---|---|"]
    prev, all_ok = None, True
    for stage in STAGES:
        problem, stamp = stamp_problem(project, stage, prev)
        all_ok = all_ok and problem is None
        lines.append(f"| {stage} | {'✅ 通过' if problem is None else '❌ 未通过'} | {stamp.get('passed_at', '') if stamp else problem} |")
        prev = stamp["seal"] if stamp else None
    failures, warnings = [], []
    for stage in STAGES:
        log = project / f"_gate/log/{stage}.json"
        if log.is_file():
            try:
                record = json.loads(log.read_text(encoding="utf-8"))
                failures += [f"{stage}：{x}" for x in record.get("failed", [])]
                warnings += [f"{stage}：{x}" for x in record.get("warnings", [])]
            except ValueError:
                failures.append(f"{stage}：失败记录损坏")
    lines += ["", "## 最近一次失败项", ""] + ([f"- {x}" for x in failures] or ["- 无"])
    lines += ["", "## 警告（通过但要人看一眼）", ""] + ([f"- {x}" for x in warnings] or ["- 无"])
    rounds = committed_rounds(project) if (project / "_gate/rounds").is_dir() else []
    lines += ["", "## 审片轮次", ""] + ([f"- 第 {r['n']} 轮：{r['defects']} 个缺陷，工具 {r['tool']}" + ("，含案例对比 " + str(r["case"]) if r["final"] else "") for r in rounds] or ["- 无"])
    export = project / "_gate/export.json"
    outputs = {}
    if export.is_file():
        try:
            outputs = json.loads(export.read_text(encoding="utf-8")).get("outputs", {})
        except ValueError:
            outputs = {}
    lines += ["", "## 成片", ""] + ([f"- {k}: {v['path']}" for k, v in outputs.items()] or ["- 无"])
    lines += ["", "## 没有验证的部分", ""] + [f"- {x}" for x in UNVERIFIED]
    lines += ["", f"**结论：{'全部阶段通过，仍需人工确认上面未验证的部分' if all_ok else '未完成，不能说做完了'}**"]
    text = "\n".join(lines) + "\n"
    (project / "_gate").mkdir(exist_ok=True)
    (project / "_gate/report.md").write_text(text, encoding="utf-8")
    print(text)
    return 0 if all_ok else 1


# ---------- main ----------

def write_stamp(g, prev_seal, external):
    files = {rel: sha256(g.path(rel)) for rel in sorted(g.files)}
    stamp = {"stage": g.stage, "gate_sha256": sha256(GATE_FILE), "prev": prev_seal, "files": files, "style": g.style}
    if external:
        stamp["outputs"] = {n: {"path": str(p), "sha256": sha256(p)} for n, p in external.items()}
    stamp["seal"] = seal_of(stamp)
    stamp["passed_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    g.dir.mkdir(exist_ok=True)
    tmp = g.dir / f".{g.stage}.tmp"
    tmp.write_text(json.dumps(stamp, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    tmp.replace(g.dir / f"{g.stage}.json")


def main():
    argv = sys.argv[1:]
    if argv and argv[0] in ("receipt", "round", "report", "style"):
        ap = argparse.ArgumentParser(description="视频剪辑阶段闸门")
        ap.add_argument("command")
        ap.add_argument("project", type=Path)
        if argv[0] == "receipt":
            ap.add_argument("stage", choices=sorted(RECEIPT_DOCS))
            ap.add_argument("--case")
        elif argv[0] == "style":
            ap.add_argument("style", choices=STYLES)
        elif argv[0] == "round":
            ap.add_argument("action", choices=["begin", "commit"])
            ap.add_argument("--final", action="store_true")
        a = ap.parse_args(argv)
        project = a.project.resolve()
        if not project.is_dir():
            print(f"❌ 工程不存在：{project}")
            return 2
        if a.command == "style":
            return cmd_style(project, a.style)
        if a.command == "receipt":
            return cmd_receipt(project, a.stage, a.case)
        if a.command == "report":
            return cmd_report(project)
        return round_begin(project, a.final) if a.action == "begin" else round_commit(project)
    ap = argparse.ArgumentParser(description="视频剪辑阶段闸门")
    ap.add_argument("project", type=Path)
    ap.add_argument("stage", choices=STAGES)
    ap.add_argument("--mp4", action="append", help="export 阶段的成片路径")
    a = ap.parse_args(argv)
    project = a.project.resolve()
    if not project.is_dir():
        print(f"❌ 工程不存在：{project}")
        return 2
    if a.mp4 and a.stage != "export":
        print("❌ --mp4 只用于 export 阶段")
        return 2
    g = Gate(project, a.stage)
    print(f"== gate {a.stage}: {project.name} ==")
    (g.dir / f"{a.stage}.json").unlink(missing_ok=True)
    check_tool_integrity(g)
    prev_seal, stamps = check_chain(g)
    external = {}
    if stamps is not None:
        if a.stage != "plan":
            g.style = stamps["plan"]["style"]
        if a.stage == "plan":
            stage_plan(g)
        elif a.stage == "cut":
            stage_cut(g)
        elif a.stage == "preview":
            stage_preview(g, stamps)
        elif a.stage == "package":
            (stage_package_pip if g.style == PIP_STYLE else stage_package)(g)
        else:
            external = stage_export(g, stamps, a.mp4)
    (g.dir / "log").mkdir(parents=True, exist_ok=True)
    (g.dir / "log" / f"{a.stage}.json").write_text(json.dumps({"failed": g.failures, "warnings": g.warnings}, ensure_ascii=False) + "\n", encoding="utf-8")
    if g.failed:
        print(f"❌ {a.stage} 未通过：{g.failed} 项失败。修好真实问题后重跑，不要改闸门或证据。")
        return 1
    write_stamp(g, prev_seal, external)
    print(f"✅ {a.stage} 通过，已写 _gate/{a.stage}.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
