#!/usr/bin/env python3
"""gate.py 的通过/失败夹具。所有媒体都在临时目录现场合成，仓库不存测试素材。

用法: python3 tools/test_gate.py [-v]
依赖: ffmpeg/ffprobe、numpy、fonttools、brotli（工具包 setup.sh 已安装）
"""
import hashlib
import json
import os
import random
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

KIT = Path(__file__).resolve().parents[1]
ZH = ["面试不是考试", "你要讲出价值", "得到对方信任", "这才是关键"]
EN = ["An interview is not a test", "Show your value", "Earn their trust", "That is the key"]
BEHIND = [{"id": "k1", "frm": "面试", "to": "你要", "zh": "面试", "en": "interview"},
          {"id": "k2", "frm": "你要", "to": "得到", "zh": "价值", "en": "value"},
          {"id": "k3", "frm": "得到", "to": "end", "zh": "信任", "en": "trust"}]
CASE = "09-mini"
SECONDS, FRAMES = 3, 90
BASE = time.time() - 5000
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.dont_write_bytecode = True
import gate as GATE  # noqa: E402


def sh(*cmd):
    subprocess.run([str(c) for c in cmd], check=True, capture_output=True)


def noise(path, gain=None, seconds=SECONDS, extra=()):
    """合成一段响度约 -13 LUFS 的噪声。"""
    af = f"volume={gain}dB" if gain is not None else "loudnorm=I=-13:TP=-1.5:LRA=7:linear=false,aresample=48000"
    sh("ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"anoisesrc=d={seconds + 2}:c=pink:r=48000:a=0.25:s=7", "-af", f"{af},atrim=0:{seconds},asetpts=N/SR/TB",
       "-ac", "2", "-ar", "48000", *extra, path)


def make_font(path, chars, flavor=None):
    from fontTools.fontBuilder import FontBuilder
    from fontTools.pens.ttGlyphPen import TTGlyphPen
    codes = sorted({ord(c) for c in chars})
    names = [".notdef"] + [f"u{c:05X}" for c in codes]
    pen = TTGlyphPen(None)
    pen.moveTo((0, 0)); pen.lineTo((500, 0)); pen.lineTo((500, 500)); pen.closePath()
    glyph = pen.glyph()
    fb = FontBuilder(1000, isTTF=True)
    fb.setupGlyphOrder(names)
    fb.setupCharacterMap({c: f"u{c:05X}" for c in codes})
    fb.setupGlyf({n: glyph for n in names})
    fb.setupHorizontalMetrics({n: (600, 0) for n in names})
    fb.setupHorizontalHeader(ascent=800, descent=-200)
    fb.setupNameTable({"familyName": "GateTest", "styleName": "Regular"})
    fb.setupOS2()
    fb.setupPost()
    if flavor:
        fb.font.flavor = flavor
    fb.save(path)


class Env:
    """一次性合成的共享媒体。"""
    root = None

    @classmethod
    def up(cls):
        if cls.root:
            return
        cls.root = Path(tempfile.mkdtemp(prefix="gate-media-"))
        noise(cls.root / "good.wav")
        noise(cls.root / "quiet.wav", gain=-24)
        video = ["-f", "lavfi", "-i", f"testsrc2=s=1080x1920:r=30:d={SECONDS},setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709"]
        tags = ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-c:a", "aac", "-b:a", "192k"]
        sh("ffmpeg", "-v", "error", "-y", *video, "-i", cls.root / "good.wav", "-map", "0:v", "-map", "1:a", *tags, "-t", SECONDS, cls.root / "good.mp4")
        sh("ffmpeg", "-v", "error", "-y", *video, "-i", cls.root / "quiet.wav", "-map", "0:v", "-map", "1:a", *tags, "-t", SECONDS, cls.root / "quiet.mp4")
        sh("ffmpeg", "-v", "error", "-y", "-i", cls.root / "good.mp4", "-map", "0:v", "-map", "0:a", "-c:v", "copy", "-af", "adelay=100:all=1,atrim=0:3", "-c:a", "aac", "-b:a", "192k", cls.root / "late.mp4")
        sh("ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=720x1280:r=30:d=3,setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709", "-i", cls.root / "good.wav", "-map", "0:v", "-map", "1:a", *tags, "-t", SECONDS, cls.root / "small.mp4")
        sh("ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=s={2916}x{1600}:r=1:d=1", "-frames:v", "1", "-update", "1", cls.root / "sheet.jpg")
        sh("ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=black:s={2916}x{1600}:r=1:d=1", "-frames:v", "1", "-update", "1", cls.root / "blank.jpg")
        chars = "".join(ZH) + "".join(EN) + "".join(b["zh"] for b in BEHIND) + "".join(b["en"] for b in BEHIND) + "标题一二 titleTITLE母题卡片天平左右"
        sh("ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=2916x1600:r=1:d=1", "-frames:v", "1", "-update", "1", cls.root / "sheet2.jpg")
        sh("ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=2592x1536:r=1:d=1", "-frames:v", "1", "-update", "1", cls.root / "pip_sheet.jpg")
        sh("ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=2592x1536:r=1:d=1", "-frames:v", "1", "-update", "1", cls.root / "pip_sheet2.jpg")
        sh("ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=black:s=2592x1536:r=1:d=1", "-frames:v", "1", "-update", "1", cls.root / "pip_blank.jpg")
        sh("ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=432x768:r=1:d=1", "-frames:v", "1", "-update", "1", cls.root / "pip_frame.jpg")
        moving = "color=c=black:s=270x480:r=2:d=25[b];color=c=white:s=80x50:r=2:d=25[w];[b][w]overlay=x='mod(t*37,180)':y=60:shortest=1"
        patterns = {"good": moving, "blank": "color=c=black:s=270x480:r=2:d=25", "white": "color=c=white:s=270x480:r=2:d=25",
                    "still": "color=c=black:s=270x480:r=2:d=25,drawbox=x=40:y=60:w=90:h=60:color=white:t=fill",
                    "pip_good": "color=c=black:s=270x480:r=2:d=25[b];color=c=white:s=80x50:r=2:d=25[w];[b][w]overlay=x='mod(t*37,180)':y=220:shortest=1",
                    "pip_still": "color=c=black:s=270x480:r=2:d=25,drawbox=x=40:y=220:w=90:h=60:color=white:t=fill",
                    "pip_empty": "color=c=black:s=270x480:r=2:d=25[b];color=c=white:s=80x50:r=2:d=25[w];[b][w]overlay=x='mod(t*37,180)':y=20:shortest=1",
                    "pip_full": "color=c=white:s=270x480:r=2:d=25[b];color=c=black:s=40x40:r=2:d=25[w];[b][w]overlay=x='mod(t*37,180)':y=220:shortest=1"}
        for name, graph in patterns.items():
            folder = cls.root / f"rhythm_{name}"
            folder.mkdir()
            sh("ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", graph, "-frames:v", "50", "-start_number", "0", "-q:v", "3", folder / "element-%03d.jpeg")
        make_font(cls.root / "good.woff2", chars, "woff2")
        make_font(cls.root / "short.woff2", "面试", "woff2")
        make_font(cls.root / "Cherolina.otf", chars.lower() + chars)

    @classmethod
    def down(cls):
        if cls.root:
            shutil.rmtree(cls.root, ignore_errors=True)
            cls.root = None


def setUpModule():
    Env.up()


def tearDownModule():
    Env.down()


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="gate-case-"))
        self.kit = self.tmp / "kit"
        docs = [d for v in GATE.RECEIPT_DOCS.values() for d in v]
        real_cases = [str(f.relative_to(KIT)) for f in KIT.glob("cases/0*/src/C*.tsx")]
        for rel in ["tools/gate.py", "skills/behind-word-viz/scripts/fix_av_sync.py", "skills/behind-word-viz/assets/template/src/C1.tsx", "cases/prepare_case.py",
                    "skills/remotion-cut/glossary.tsv"] + docs + real_cases:
            (self.kit / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(KIT / rel, self.kit / rel)
        mini = self.kit / "cases" / CASE / "src"
        mini.mkdir(parents=True)
        (mini / "C1.tsx").write_text("export const Mini = () => <div>对照案例的一段分镜代码，用来测试并排对比</div>;\nexport const Other = 1;\n", encoding="utf-8")
        (mini / "data.ts").write_text("export const C1_DUR = 1.0;\n", encoding="utf-8")
        (mini / "Root.tsx").write_text('<Composition id="C1-mini" />\n', encoding="utf-8")
        self.env = {**os.environ, "FAKE_FRAMES": str(Env.root / "rhythm_good")}
        self.p = self.tmp / "proj"
        self.tick = BASE
        self.build()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    # ---------- 夹具 ----------
    def put(self, rel, content):
        path = self.p / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, Path):
            shutil.copy(content, path)
        elif isinstance(content, str):
            path.write_text(content, encoding="utf-8")
        else:
            path.write_text(json.dumps(content, ensure_ascii=False), encoding="utf-8")
        self.age(rel)
        return path

    def age(self, rel):
        self.tick += 10
        os.utime(self.p / rel, (self.tick, self.tick))

    def build(self):
        tokens, wid = [], 0
        at = 0.0
        spoken = ["呃"] + list("".join(ZH))
        words = {"面试": 2, "考试": 2, "价值": 2, "得到": 2, "对方": 2, "信任": 2, "关键": 2}
        i = 0
        while i < len(spoken):
            pair = "".join(spoken[i:i + 2])
            n = words.get(pair, 1)
            for ch in spoken[i:i + n]:
                tokens.append({"t": ch, "s": round(at, 3), "e": round(at + 0.1, 3), "w": wid, "punct": ""})
                at += 0.1
            wid += 1
            i += n
        self.tokens = tokens
        self.raw = "# 断句稿\n呃|" + "|".join("".join(ZH)) + "。\n"
        layout, n = ["[呃]"], 0
        rows = ["[呃]|" + "|".join(ZH[0]) + "。"] + ["|".join(z) + "。" for z in ZH[1:]]
        self.script = "# 断句稿\n" + "\n".join(rows) + "\n"
        self.put("_cut/lines.tsv", "0.000\t1.000\t呃面试不是考试\n1.000\t2.000\t你要讲出价值得到对方信任\n2.000\t3.000\t这才是关键\n")
        self.put("src/Root.tsx", '<Composition id="A-气口预览" /><Composition id="C1-面试" />\n')
        self.put("_gate/plan.md", self.plan_text())
        self.answer("plan")
        self.answer("cut")
        self.put("_cut/tokens.json", tokens)
        self.put("_cut/script.raw.txt", self.raw)
        self.put("_cut/script.txt", self.script)
        self.put("public/cut_audio.wav", Env.root / "good.wav")
        self.put("public/cut_audio_1.wav", Env.root / "good.wav")
        segs = [{"at": 0, "from": 3, "to": 93}]
        self.edl = {"fps": 30, "frames": FRAMES, "audio": "cut_audio_1.wav", "segs": segs}
        self.subs = [[i * 0.75, (i + 1) * 0.75, z] for i, z in enumerate(ZH)]
        self.put("src/edl_preview.ts", "export const EDL = " + json.dumps(self.edl, ensure_ascii=False) + ";\nexport const EDL_SUBS: [number, number, string][] = [];\n")
        self.put("_cut/edl.json", self.edl)
        self.put("_cut/subs.json", self.subs)
        self.put("_cut/qa.json", self.qa())
        self.put("_gate/proofread.md", self.proofread())

    def proofread(self, subs=None, rows=(), none="逐行对着上下文读过，没有同音字、人名和数字要改"):
        subs = subs or self.subs
        text = f"# 校对\n通读：共 {len(subs)} 条字幕，首行「{subs[0][2]}」，末行「{subs[-1][2]}」\n"
        if rows:
            text += "## 疑点\n| 时间 | 听到 | 定稿 | 理由 |\n|---|---|---|---|\n" + "".join(f"| {' | '.join(map(str, r))} |\n" for r in rows)
        elif none:
            text += f"无疑点：{none}\n"
        return text

    def glossary(self, *rows):
        self.kit.joinpath("skills/remotion-cut/glossary.tsv").write_text("# 测试术语表\n" + "".join("\t".join(r) + "\n" for r in rows), encoding="utf-8")

    def qa(self, **kw):
        lufs = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(self.p / "public/cut_audio.wav"), "-af", "ebur128=framelog=quiet", "-f", "null", "-"], capture_output=True, text=True).stderr
        import re
        value = float(re.findall(r"I:\s+(-?[\d.]+) LUFS", lufs)[-1])
        report = {"frames": FRAMES, "seconds": 3.0, "segments": 1, "audio_frames_expected": FRAMES * 1600, "lufs": value, "true_peak_dbfs": -1.5, "text_ratio": 0.97, "peak_cut_flags": [], "missing_or_changed": [], "heard_extra": []}
        report.update(kw)
        return report

    def answer(self, stage, case=None, wrong=False):
        cmd = [sys.executable, str(self.kit / "tools/gate.py"), "receipt", str(self.p), stage] + (["--case", case] if case else [])
        subprocess.run(cmd, check=True, capture_output=True)
        folder = self.p / "_gate/receipts"
        challenge = json.loads((folder / f"{stage}.challenge.json").read_text(encoding="utf-8"))
        rows = []
        for item in challenge["items"]:
            lines = (self.kit / item["doc"]).read_text(encoding="utf-8").splitlines()
            rows += [f"- {item['doc']}:{n}: {'这一行我没有读过随便写' if wrong else lines[n - 1]}" for n in item["lines"]]
        (folder / f"{stage}.md").write_text("\n".join(rows) + "\n", encoding="utf-8")
        self.age(f"_gate/receipts/{stage}.challenge.json")
        self.age(f"_gate/receipts/{stage}.md")

    @staticmethod
    def opening(name, first, payoff, sec=2, screen5="否"):
        return f"""### {name}
第一句：「{first}」
兑现句：「{payoff}」
兑现秒：{sec}
筛1：是，{first}一听就懂没有术语
筛2：是，说的是求职者自己的面试处境
筛3：是，留下的是正在找工作的人
筛4：是，正文第二句就给出讲价值的做法
筛5：{screen5}，换到别的选题这句话就不能用
"""

    @classmethod
    def plan_text(cls, first="面试不是考试", second="你要讲出价值", cover="别考试", payoff="你要讲出价值", openings=None, angles=5, title="面试别当考试答", body="很多人把面试当考试，只求答对。真正有用的是讲出自己的价值。", action_quote="这才是关键"):
        block = openings if openings is not None else cls.opening("开头A", first, payoff) + cls.opening("开头B", second, "这才是关键")
        all_angles = [("面试不是考试", "选用", "冲突最强，全片都在回答这件事"), ("讲出价值的方法", "放弃", "方法太短撑不起完整的一条"), ("怎样赢得信任", "放弃", "素材里没有具体例子支撑"),
                      ("求职者的焦虑", "放弃", "原话没有直接谈到情绪"), ("面试官怎么想", "放弃", "讲者没有站在面试官视角展开"), ("薪资谈判", "放弃", "这段素材完全没有提到薪资")]
        rows = "\n".join(f"| {a} | {b} | {c} |" for a, b, c in all_angles[:angles])
        return f"""# 计划
## 内容地图
- 0:00–0:01 观点：面试和考试的区别
- 0:01–0:03 方法：讲出价值、赢得信任
## 切片表
| 序号 | 时间段 | 时长 | 核心观点 |
|---|---|---|---|
| 1 | 0:00–0:03 | 3 秒 | 面试要讲价值 |
## 候选角度
| 角度 | 结论 | 理由 |
|---|---|---|
{rows}
## 观众动作
| 动作 | 回答 | 原话 |
|---|---|---|
| 停留 | 第一句直接否定大家的常识 | 面试不是考试 |
| 看下去 | 想知道不是考试那该怎么答 | 你要讲出价值 |
| 点赞 | 说中了自己一直答题的毛病 | 面试不是考试 |
| 评论 | 想分享自己被面试官追问的经历 | 得到对方信任 |
| 关注 | 还想看更多求职的具体做法 | {action_quote} |
## 开头
{block}## 标题
{title}
## 封面字
{cover}
## 正文
{body}
## 标签
#面试 #求职
## 发布时间
周三 20:30
## 待确认的词
无人名和数字需要确认
## 风险表
| 位置 | 风险 | 处理 |
|---|---|---|
| 全片 | 无敏感表述 | 保留 |
"""

    def package_files(self):
        self.put("_work/c1_subs.json", self.subs)
        self.put("_work/c1_segs.json", {"duration": 3.0, "segs": [[0, 3, 0.1]], "source": "_cut/master.mp4"})
        self.put("_work/en/c1.txt", self.en_text())
        self.put("_work/behind_spec.json", {"c1": BEHIND})
        table = [[s[0], s[1], s[2], e] for s, e in zip(self.subs, EN)]
        self.put("src/data.ts", f"export const C1_SUBS: [number, number, string, string][] = {json.dumps(table, ensure_ascii=False)};\nexport const C1_DUR = 3.0;\n")
        placed = [dict(id=b["id"], from_=i + .1, to=i + .9, zh=b["zh"], size=230, y=800, en=b["en"]) for i, b in enumerate(BEHIND)]
        self.put("src/behind.ts", "export type BehindSpec = {};\nexport const BEHIND_C1: BehindSpec[] = " + json.dumps(placed, ensure_ascii=False) + ";\n")
        self.put("src/C1.tsx", self.c1_source())
        self.put("src/Root.tsx", '<Composition id="A-气口预览" /><Composition id="C1-面试" />\n')
        self.put("src/fontVersion.ts", 'export const FONT_V = { houzun: "houzun-a.woff2", sub: "sub_cn-a.woff2" };\n')
        self.put("public/fonts/houzun-a.woff2", Env.root / "good.woff2")
        self.put("public/fonts/sub_cn-a.woff2", Env.root / "good.woff2")
        self.put("public/fonts/Cherolina.otf", Env.root / "Cherolina.otf")
        self.fake_tsc(0)
        self.put("_gate/storyboard.md", self.storyboard())
        self.answer("package", CASE)
        for i in range(3):
            self.put(f"out/seq/c1/element-{i:02d}.jpeg", Env.root / "rhythm_good/element-000.jpeg")
        self.put("out/seq/sheet_c1_0.jpg", Env.root / "sheet.jpg")
        self.do_round(defects=1)
        self.put("src/C1.tsx", self.c1_source() + "// 第二版：天平换到台词落点\n")
        self.put("out/seq/sheet_c1_0.jpg", Env.root / "sheet2.jpg")
        self.do_round(defects=0, final=True)
        self.put("_gate/review.md", "### sheet_c1_0.jpg\n检查：字没有截断，大字停留够长，上方不拥挤\n修复：无\n")

    @staticmethod
    def en_text(zh=ZH, en=EN):
        return "".join(f"{z} | {e}\n" for z, e in zip(zh, en))

    HOLD = "天平两端已经摆满，讲者在收束结论，换图会抢走最后一句的注意力"

    def review_text(self, sheet="sheet_c1_0.jpg", holds=()):
        text = f"### {sheet}\n检查：字没有截断，大字停留够长，上方不拥挤\n修复：无\n"
        if holds:
            text += "## 静止段\n| 切片 | 时间段 | 理由 |\n|---|---|---|\n" + "".join(f"| {c} | {t} | {r} |\n" for c, t, r in holds)
        return text

    @staticmethod
    def c1_source():
        return """const Scale: React.FC<{ side: string }> = ({ side }) => <div>{side}</div>;
export const C1 = () => (<Clip n="c1" title={["标题一", "标题二", "title"]}>
  <Appear from={1} to={2}><Scale side="左" /></Appear>
  <Appear from={2} to={3}><Scale side="右" /></Appear>
</Clip>);
"""

    @staticmethod
    def storyboard(visual="一张试卷落到桌面上被盖章", answer="看到考试的压迫感，比听到更直接", word="面试"):
        return f"""## c1
| 时间 | 口播 | 画面 | 画面比耳朵多给了什么 |
|---|---|---|---|
| 0.0-0.7 | 面试不是考试 | {visual} | {answer} |
| 0.8-1.4 | 你要讲出价值 | 天平左边升起一枚金币 | 把抽象的价值变成能称重的东西 |
| 1.6-2.9 | 得到对方信任 | 天平右边两只手握住 | 补上人和人之间的关系变化 |
## c1 人后大字
| 词 | 时间 | 原话 | 判断理由 |
|---|---|---|---|
| {word} | 0.1-0.9 | 面试不是考试 | 全片要改变的对象就是面试 |
| 价值 | 1.1-1.9 | 你要讲出价值 | 这是讲者给出的核心判断 |
| 信任 | 2.1-2.9 | 得到对方信任 | 这是讲价值之后的结果判断 |
"""

    def round_cmd(self, *args):
        return subprocess.run([sys.executable, str(self.kit / "tools/gate.py"), "round", str(self.p), *args], capture_output=True, text=True, env=self.env)

    def round_text(self, n, defects=1, tool="Codex 图片查看", codes=None, compare=True):
        state = json.loads((self.p / f"_gate/rounds/round-{n}/open.json").read_text(encoding="utf-8"))
        lines = [f"看图工具：{tool}", "## 视觉码"]
        for name, c in state["codes"].items():
            code = next(f"{i:02d}" for i in range(100) if hashlib.sha256((c["salt"] + f"{i:02d}").encode()).hexdigest() == c["sha256"])
            lines.append(f"- {name}={codes if codes else code}")
        lines += ["## 缺陷", "| 时间 | 帧 | 问题 | 修复 |", "|---|---|---|---|"]
        lines += [f"| {i} | out/seq/c1/element-{i:02d}.jpeg | 第{i}秒字压到头顶 | 下移四十像素 |" for i in range(defects)]
        if state["final"] and compare:
            lines += ["## 对比", "- 版式：本片上下分区和案例一致，图卡略小", "- 字号：大字和案例同为二百三十像素", "- 密度：同屏元素比案例少一件", "- 动效：天平摆动比案例的落卡更慢", "- 画质：图片清晰度和案例接近没有糊", "- 字幕安全：字幕和案例都留在下方安全区"]
        return "\n".join(lines) + "\n"

    def do_round(self, defects=1, final=False):
        args = ["begin"] + (["--final"] if final else [])
        r = self.round_cmd(*args)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        n = len(list((self.p / "_gate/rounds").glob("round-*")))
        (self.p / f"_gate/rounds/round-{n}/round.md").write_text(self.round_text(n, defects), encoding="utf-8")
        r = self.round_cmd("commit")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for f in (self.p / "_gate/rounds").rglob("*"):
            if f.is_file():
                self.tick += 1
                os.utime(f, (self.tick, self.tick))

    def fake_tsc(self, code):
        bin_dir = self.p / "node_modules/.bin"
        bin_dir.mkdir(parents=True, exist_ok=True)
        path = bin_dir / "tsc"
        path.write_text(f"#!/bin/sh\n{'echo src/C1.tsx: error TS2322' if code else ''}\nexit {code}\n", encoding="utf-8")
        path.chmod(path.stat().st_mode | stat.S_IEXEC)
        fake = bin_dir / "remotion"
        fake.write_text('#!/bin/sh\nmkdir -p "$4"\ncp "$FAKE_FRAMES"/*.jpeg "$4"/\n', encoding="utf-8")
        fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
        if os.name == "nt":
            (bin_dir / "tsc.cmd").write_text(
                f"@echo off\r\n{'echo src/C1.tsx: error TS2322\r\n' if code else ''}exit /b {code}\r\n",
                encoding="utf-8",
            )
            (bin_dir / "remotion.cmd").write_text(
                f'@echo off\r\n"{sys.executable}" -c "import glob, os, shutil, sys; d = sys.argv[1]; os.makedirs(d, exist_ok=True); [shutil.copy2(f, d) for f in glob.glob(os.path.join(os.environ[\'FAKE_FRAMES\'], \'*.jpeg\'))]" %4\r\n',
                encoding="utf-8",
            )

    def gate(self, stage, *extra):
        r = subprocess.run([sys.executable, str(self.kit / "tools/gate.py"), str(self.p), stage, *extra], capture_output=True, text=True, env=self.env)
        return r.returncode, r.stdout + r.stderr

    def passes(self, stage, *extra):
        code, out = self.gate(stage, *extra)
        self.assertEqual(code, 0, out)
        self.assertTrue((self.p / f"_gate/{stage}.json").exists())
        return out

    def fails(self, stage, needle, *extra):
        code, out = self.gate(stage, *extra)
        self.assertNotEqual(code, 0, out)
        self.assertIn(needle, out)
        self.assertFalse((self.p / f"_gate/{stage}.json").exists())
        self.assertIn("❌", out)
        return out

    def to(self, stage):
        order = ["plan", "cut", "preview", "package", "export"]
        for s in order[:order.index(stage)]:
            if s == "preview":
                self.put("_gate/user_confirmed_cut.txt", "可以，继续包装")
            if s == "package":
                self.package_files()
            self.passes(s)
        if stage == "preview":
            self.put("_gate/user_confirmed_cut.txt", "可以，继续包装")
        if stage == "package":
            self.package_files()
        if stage == "export":
            self.put("public/aroll_c1.mp4", Env.root / "good.mp4")
            self.put("_gate/user_confirmed_export.txt", "导出吧")

    def final(self, name="good.mp4"):
        target = self.p / "final.mp4"
        shutil.copy(Env.root / name, target)
        self.age("final.mp4")
        return "--mp4", str(target)


class PlanStage(Case):
    def test_pass(self):
        out = self.passes("plan")
        stamp = json.loads((self.p / "_gate/plan.json").read_text(encoding="utf-8"))
        self.assertIn("_gate/plan.md", stamp["files"])
        self.assertIn("✅", out)

    def test_placeholder(self):
        self.put("_gate/plan.md", self.plan_text().replace("面试别当考试答", "TODO"))
        self.fails("plan", "占位")

    def test_placeholder_cn(self):
        self.put("_gate/plan.md", self.plan_text().replace("周三 20:30", "待补 20:30"))
        self.fails("plan", "占位")

    def test_fake_first_line(self):
        self.put("_gate/plan.md", self.plan_text(first="这句话根本没人说过"))
        self.fails("plan", "在逐字稿里")

    def test_first_line_ignores_punctuation_and_crosses_lines(self):
        self.put("_gate/plan.md", self.plan_text(first="考试，你要讲出价值！"))
        self.passes("plan")

    def test_cover_too_long(self):
        self.put("_gate/plan.md", self.plan_text(cover="面试不是考试"))
        self.fails("plan", "封面字")

    def test_one_opening(self):
        self.put("_gate/plan.md", self.plan_text(openings=self.opening("开头A", "面试不是考试", "你要讲出价值")))
        self.fails("plan", "开头 2–3 版")

    def test_missing_section(self):
        self.put("_gate/plan.md", self.plan_text().replace("## 风险表", "## 其他"))
        self.fails("plan", "风险表")

    def test_receipt_missing(self):
        (self.p / "_gate/receipts/plan.md").unlink()
        self.fails("plan", "receipts/plan.md")

    def test_receipt_wrong(self):
        self.answer("plan", wrong=True)
        self.fails("plan", "回执内容正确")

    def test_receipt_doc_changed(self):
        with open(self.kit / GATE.RECEIPT_DOCS["plan"][0], "a", encoding="utf-8") as f:
            f.write("\n新增一行\n")
        self.fails("plan", "回执文档未变")

    def test_too_few_angles(self):
        self.put("_gate/plan.md", self.plan_text(angles=4))
        self.fails("plan", "候选角度")

    def test_audience_quote_fake(self):
        self.put("_gate/plan.md", self.plan_text(action_quote="这句逐字稿里没有"))
        self.fails("plan", "观众动作「关注」")

    def test_payoff_too_late(self):
        block = self.opening("开头A", "面试不是考试", "你要讲出价值", sec=20) + self.opening("开头B", "你要讲出价值", "这才是关键")
        self.put("_gate/plan.md", self.plan_text(openings=block))
        self.fails("plan", "15 秒内兑现")

    def test_five_questions(self):
        block = self.opening("开头A", "面试不是考试", "你要讲出价值", screen5="是") + self.opening("开头B", "你要讲出价值", "这才是关键")
        self.put("_gate/plan.md", self.plan_text(openings=block))
        self.fails("plan", "过五问")

    def test_stock_phrase(self):
        self.put("_gate/plan.md", self.plan_text(title="90%的人都答错面试"))
        self.fails("plan", "烂大街")

    def test_banned_copy(self):
        self.put("_gate/plan.md", self.plan_text(body="首先要明白，面试不是考试，讲出自己的价值才是真正有用的事情。"))
        self.fails("plan", "禁用词")


class CutStage(Case):
    def setUp(self):
        super().setUp()
        self.passes("plan")

    def test_pass(self):
        self.passes("cut")

    def test_requires_plan(self):
        (self.p / "_gate/plan.json").unlink()
        self.fails("cut", "上一阶段戳记有效：plan")

    def test_plan_changed(self):
        self.put("_gate/plan.md", self.plan_text() + "\n补一句\n")
        self.fails("cut", "文件改过")

    def test_tampered_stamp(self):
        path = self.p / "_gate/plan.json"
        stamp = json.loads(path.read_text(encoding="utf-8"))
        stamp["files"]["_gate/plan.md"] = "0" * 64
        path.write_text(json.dumps(stamp), encoding="utf-8")
        self.fails("cut", "封印不符")

    def test_unedited_script(self):
        self.put("_cut/script.txt", self.raw)
        for rel in ("_cut/edl.json", "_cut/subs.json", "_cut/qa.json"):
            self.age(rel)
        self.fails("cut", "真实修改")

    def test_punctuation_only_edit(self):
        self.put("_cut/script.txt", self.raw.replace("。", "，"))
        for rel in ("_cut/edl.json", "_cut/subs.json", "_cut/qa.json"):
            self.age(rel)
        self.fails("cut", "真实修改")

    def test_stale_edl(self):
        self.put("_cut/script.txt", self.script + "\n")
        self.fails("cut", "_cut/edl.json 比 _cut/script.txt 新")

    def test_stale_qa(self):
        self.age("_cut/edl.json")
        self.fails("cut", "_cut/qa.json 比 _cut/edl.json 新")

    def test_low_text_ratio(self):
        self.put("_cut/qa.json", self.qa(text_ratio=0.5))
        self.fails("cut", "复听文字匹配率")

    def test_peak_cut_flag(self):
        self.put("_cut/qa.json", self.qa(peak_cut_flags=[[1, "出点", 1, 9]]))
        self.fails("cut", "波峰")

    def test_fake_qa_lufs(self):
        self.put("_cut/qa.json", self.qa(lufs=-5.0))
        self.fails("cut", "qa.json 响度与实测一致")

    def test_wrong_lufs(self):
        for rel in ("public/cut_audio.wav", "public/cut_audio_1.wav"):
            self.put(rel, Env.root / "quiet.wav")
        self.put("_cut/qa.json", self.qa())
        self.fails("cut", "实测响度")

    def write_subs(self, subs):
        self.put("_cut/subs.json", subs)
        self.age("_cut/qa.json")

    def test_long_subtitle(self):
        self.write_subs([[0, 1, "面试不是考试你要讲出价值"], [1, 2, "得到对方信任"], [2, 3, "这才是关键"]])
        self.fails("cut", "字宽")

    def test_split_word(self):
        self.write_subs([[0, 1, "面试不是考"], [1, 1.5, "试"], [1.5, 2, "你要讲出价值"], [2, 2.5, "得到对方信任"], [2.5, 3, "这才是关键"]])
        self.fails("cut", "拆到两行")

    def test_sentence_end_is_not_word_split(self):
        tokens = json.loads((self.p / "_cut/tokens.json").read_text(encoding="utf-8"))
        at = next(i for i, t in enumerate(tokens) if t["t"] == "试" and tokens[i + 1]["t"] == "你")
        tokens[at + 1]["w"] = tokens[at]["w"]
        self.put("_cut/tokens.json", tokens)
        self.age("_cut/edl.json"); self.age("_cut/subs.json"); self.age("_cut/qa.json")
        self.assertNotIn("拆到两行（", self.gate("cut")[1])

    def test_numeral_end_is_not_word_split(self):
        rows = [[{"i": 0, "t": "二", "w": 7, "keep": True, "show": "二", "stop": False}], [{"i": 1, "t": "好", "w": 7, "keep": True, "show": "好", "stop": False}, {"i": 2, "t": "的", "w": 8, "keep": True, "show": "的", "stop": False}]]
        gate = GATE.Gate(self.p, "cut")
        GATE.check_subtitles(gate, [[0, 1, "二"], [1, 2, "好的"]], rows)
        self.assertEqual(gate.failed, 0)

    def test_subs_not_from_script(self):
        self.write_subs([[0, 1, "完全不同的字幕"]])
        self.fails("cut", "字幕内容与断句稿一致")

    def test_function_word_line_start(self):
        tokens = json.loads((self.p / "_cut/tokens.json").read_text(encoding="utf-8"))
        for t in tokens:
            if t["t"] == "得":
                t["w"] = 900
            if t["t"] == "到":
                t["w"] = 901
        self.put("_cut/tokens.json", tokens)
        self.fails("cut", "行首没有虚词")

    def test_compound_word_line_start_allowed(self):
        self.assertIn("得到对方信任", ZH)
        self.passes("cut")

    def test_receipt_required(self):
        (self.p / "_gate/receipts/cut.md").unlink()
        self.fails("cut", "receipts/cut.md")

    # ---------- 同音字校对 ----------
    def corrected(self):
        """把「价」的字幕改成「加」（音频不变），返回这个词在逐字稿里的时间。"""
        self.put("_cut/script.txt", self.script.replace("|价|", "|价{加}|"))
        subs = [[s[0], s[1], s[2].replace("价", "加")] for s in self.subs]
        for rel, data in (("_cut/edl.json", self.edl), ("_cut/subs.json", subs), ("_cut/qa.json", self.qa())):
            self.put(rel, data)
        return subs, next(t["s"] for t in self.tokens if t["t"] == "价")

    def test_proofread_missing(self):
        (self.p / "_gate/proofread.md").unlink()
        self.fails("cut", "_gate/proofread.md")

    def test_proofread_stale_after_recut(self):
        self.age("_cut/subs.json")
        self.age("_cut/qa.json")
        self.fails("cut", "_gate/proofread.md 比 _cut/subs.json 新")

    def test_proofread_read_through_must_match_subs(self):
        self.put("_gate/proofread.md", self.proofread(subs=self.subs[:-1]))
        self.fails("cut", "通读声明对得上当前字幕")

    def test_proofread_without_read_through(self):
        self.put("_gate/proofread.md", "无疑点：逐行对着上下文读过，没有同音字要改\n")
        self.fails("cut", "通读声明对得上当前字幕")

    def test_proofread_no_suspects_needs_reason(self):
        self.put("_gate/proofread.md", self.proofread(none=""))
        self.fails("cut", "无疑点：理由")

    def test_changed_word_must_be_listed(self):
        subs, at = self.corrected()
        self.put("_gate/proofread.md", self.proofread(subs=subs))
        out = self.fails("cut", "改过的字都登记在疑点表")
        self.assertIn("价→加", out)

    def test_changed_word_listed_passes(self):
        subs, at = self.corrected()
        self.put("_gate/proofread.md", self.proofread(subs=subs, rows=[(f"{at:.2f}", "价值", "加值", "上下文讲的是给产品加值，不是价值")]))
        self.passes("cut")

    def test_suspect_time_must_match_transcript(self):
        subs, at = self.corrected()
        self.put("_gate/proofread.md", self.proofread(subs=subs, rows=[("40.0", "价值", "加值", "上下文讲的是给产品加值，不是价值")]))
        self.fails("cut", "逐字稿这个时间附近没有")

    def test_suspect_final_must_be_in_subs(self):
        subs, at = self.corrected()
        self.put("_gate/proofread.md", self.proofread(subs=subs, rows=[(f"{at:.2f}", "价值", "佳值", "上下文讲的是给产品加值，不是价值")]))
        self.fails("cut", "不在当前字幕里")

    def test_suspect_kept_as_heard_passes(self):
        at = next(t["s"] for t in self.tokens if t["t"] == "价")
        self.put("_gate/proofread.md", self.proofread(rows=[(f"{at:.2f}", "价值", "价值", "怀疑是加值，回听上下文确认讲的就是价值")]))
        self.passes("cut")

    def test_glossary_wrong_term_left_in_subs(self):
        self.glossary(("考试", "考核", "exam"))
        out = self.fails("cut", "术语表列出的错词")
        self.assertIn("考试→考核", out)

    def test_repo_glossary_has_portfolio_entry(self):
        self.assertIn(("作品级", "作品集", "portfolio"), GATE.load_glossary())

    def test_payoff_late_in_cut(self):
        self.put("_gate/plan.md", self.plan_text(payoff="这才是关键"))
        self.passes("plan")
        late = [[0, .75, ZH[0]], [.75, 1.5, ZH[1]], [1.5, 2.2, ZH[2]], [20.0, 21.0, ZH[3]]]
        self.write_subs(late)
        self.fails("cut", "秒内出现兑现句")

    def test_payoff_found_through_corrected_subtitle(self):
        rows = {"parts": GATE.parse_script(self.p / "_cut/script.txt", self.tokens)[0]}["parts"]
        for row in rows:
            for token in row:
                if token["t"] == "价":
                    token["show"] = "加"
        subs = [[0, .75, ZH[0]], [.75, 1.5, ZH[1].replace("价", "加")], [1.5, 2.2, ZH[2]], [2.2, 3, ZH[3]]]
        gate = GATE.Gate(self.p, "cut")
        GATE.check_payoff(gate, self.plan_text(), subs, rows)
        self.assertEqual(gate.failed, 0)

    def test_opening_not_used(self):
        self.put("_gate/plan.md", self.plan_text(first="你要讲出价值", second="这才是关键", payoff="这才是关键"))
        self.passes("plan")
        self.fails("cut", "plan.md 里的一版")


class PreviewStage(Case):
    def setUp(self):
        super().setUp()
        self.to("preview")

    def test_pass(self):
        self.passes("preview")

    def test_full_auto_pass(self):
        self.put("_gate/user_confirmed_cut.txt", "FULL_AUTO: 全自动做完，不用问我")
        self.passes("preview")

    def test_missing_confirmation(self):
        (self.p / "_gate/user_confirmed_cut.txt").unlink()
        self.fails("preview", "user_confirmed_cut.txt")

    def test_empty_confirmation(self):
        self.put("_gate/user_confirmed_cut.txt", "# 这里写原话\n")
        self.fails("preview", "确认")

    def test_paraphrased_confirmation(self):
        self.put("_gate/user_confirmed_cut.txt", "用户已确认")
        self.fails("preview", "转述")

    def test_negative_reply(self):
        self.put("_gate/user_confirmed_cut.txt", "不行，开头重剪")
        self.fails("preview", "否定")

    def test_full_auto_without_literal(self):
        self.put("_gate/user_confirmed_cut.txt", "FULL_AUTO: 继续")
        self.fails("preview", "FULL_AUTO")

    def test_confirmation_older_than_evidence(self):
        path = self.p / "_gate/user_confirmed_cut.txt"
        os.utime(path, (BASE, BASE))
        self.fails("preview", "确认晚于")

    def test_cut_changed_after_stamp(self):
        self.put("_cut/script.txt", self.script + "# 改过\n")
        self.fails("preview", "文件改过")

    def test_preview_data_stale(self):
        self.put("src/edl_preview.ts", 'export const EDL = {"frames": 1, "segs": []};\n')
        self.put("_gate/user_confirmed_cut.txt", "可以")
        self.fails("preview", "预览数据")


class PackageStage(Case):
    def setUp(self):
        super().setUp()
        self.to("package")

    def refresh_review(self):
        self.age("out/seq/sheet_c1_0.jpg")
        self.age("_gate/review.md")

    def test_pass(self):
        self.passes("package")

    def test_requires_preview(self):
        (self.p / "_gate/preview.json").unlink()
        self.fails("package", "上一阶段戳记有效：preview")

    def test_en_count(self):
        self.put("_work/en/c1.txt", self.en_text(ZH[:-1], EN[:-1]))
        self.refresh_review()
        self.fails("package", "英文行数")

    def test_en_punctuation(self):
        self.put("_work/en/c1.txt", self.en_text(ZH, [EN[0] + "."] + EN[1:]))
        self.refresh_review()
        self.fails("package", "英文没有标点")

    def test_en_without_chinese_is_rejected(self):
        self.put("_work/en/c1.txt", "\n".join(EN) + "\n")
        self.refresh_review()
        self.fails("package", "英文对应当前中文字幕")

    def test_en_stale_after_chinese_changed(self):
        self.put("_work/en/c1.txt", self.en_text([ZH[0], "你要讲出加值"] + ZH[2:], EN))
        self.refresh_review()
        out = self.fails("package", "英文对应当前中文字幕")
        self.assertIn("第 2 行", out)

    def test_glossary_english_term(self):
        self.glossary(("加值", "价值", "worth"))
        out = self.fails("package", "的英文用了 worth")
        self.assertIn("你要讲出价值", out)

    def test_glossary_english_term_in_neighbour_line_passes(self):
        self.glossary(("加值", "价值", "trust"))
        self.passes("package")

    def test_make_data_rejects_stale_english(self):
        script = KIT / "skills/behind-word-viz/scripts/make_data.py"
        self.put("_work/en/c1.txt", self.en_text([ZH[0], "你要讲出加值"] + ZH[2:], EN))
        r = subprocess.run([sys.executable, str(script), str(self.p)], capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("第 2 行", r.stderr)
        self.put("_work/en/c1.txt", self.en_text())
        r = subprocess.run([sys.executable, str(script), str(self.p)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('"你要讲出价值", "Show your value"', (self.p / "src/data.ts").read_text(encoding="utf-8"))

    def test_too_few_behind(self):
        self.put("_work/behind_spec.json", {"c1": BEHIND[:2]})
        self.refresh_review()
        self.fails("package", "人后大字")

    def test_template_c1(self):
        self.put("src/C1.tsx", (KIT / "skills/behind-word-viz/assets/template/src/C1.tsx").read_text(encoding="utf-8"))
        self.refresh_review()
        self.fails("package", "已按本片重写")

    def test_no_foreground(self):
        self.put("src/C1.tsx", 'export const C1 = () => (<Clip n="c1" title={["标题一", "标题二", "title"]}><Sfx at={1} /></Clip>);\n')
        self.refresh_review()
        self.fails("package", "前景母题")

    def test_root_example_id(self):
        self.put("src/Root.tsx", '<Composition id="A-气口预览" /><Composition id="C1-示例" />\n')
        self.refresh_review()
        self.fails("package", "Root id")

    def test_tsc_failure(self):
        self.fake_tsc(1)
        self.fails("package", "tsc 通过")

    def test_font_missing_chars(self):
        self.put("public/fonts/sub_cn-a.woff2", Env.root / "short.woff2")
        self.refresh_review()
        self.fails("package", "字幕字体")

    def test_sheet_stale(self):
        self.age("src/C1.tsx")
        self.fails("package", "比 src 和包装数据新")

    def test_sheet_missing(self):
        (self.p / "out/seq/sheet_c1_0.jpg").unlink()
        self.fails("package", "联系表数量")

    def test_sheet_fake_blank(self):
        self.put("out/seq/sheet_c1_0.jpg", Env.root / "blank.jpg")
        self.age("_gate/review.md")
        self.fails("package", "真实联系表")

    def test_review_missing_sheet(self):
        self.put("_gate/review.md", "### sheet_c1_9.jpg\n检查：字没有截断，大字停留够长\n修复：无\n")
        self.fails("package", "逐张列出")

    def test_review_without_findings(self):
        self.put("_gate/review.md", "### sheet_c1_0.jpg\n检查：看了\n修复：无\n")
        self.fails("package", "写了检查内容")


class CraftStage(Case):
    def setUp(self):
        super().setUp()
        self.to("package")

    def test_receipt_requires_case(self):
        r = subprocess.run([sys.executable, str(self.kit / "tools/gate.py"), "receipt", str(self.p), "package"], capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("--case", r.stdout)

    def test_storyboard_missing(self):
        (self.p / "_gate/storyboard.md").unlink()
        self.fails("package", "storyboard.md")

    def test_visual_repeats_subtitle(self):
        self.put("_gate/storyboard.md", self.storyboard(visual="屏幕打出面试不是考试"))
        self.fails("package", "不是字幕复述")

    def test_empty_answer(self):
        self.put("_gate/storyboard.md", self.storyboard(answer="无"))
        self.fails("package", "回答了画面多给什么")

    def test_duplicate_answer(self):
        self.put("_gate/storyboard.md", self.storyboard(answer="把抽象的价值变成能称重的东西"))
        self.fails("package", "各拍回答不重复")

    def test_behind_word_not_spoken(self):
        spec = [dict(BEHIND[0], zh="胡说"), BEHIND[1], BEHIND[2]]
        placed = [dict(id=b["id"], from_=i + .1, to=i + .9, zh=b["zh"], size=230, y=800, en=b["en"]) for i, b in enumerate(spec)]
        self.put("_work/behind_spec.json", {"c1": spec})
        self.put("src/behind.ts", "export type BehindSpec = {};\nexport const BEHIND_C1: BehindSpec[] = " + json.dumps(placed, ensure_ascii=False) + ";\n")
        self.fails("package", "来自该时段口播")

    def test_static_stretch_needs_reason(self):
        self.env["FAKE_FRAMES"] = str(Env.root / "rhythm_still")
        out = self.fails("package", "静止段 7.5-24.5s")
        self.assertIn("写了理由", out)
        self.assertIn("| c1 | 7.5-24.5 |", out)

    def test_static_stretch_with_reason_is_warning(self):
        self.env["FAKE_FRAMES"] = str(Env.root / "rhythm_still")
        self.put("_gate/review.md", self.review_text(holds=[("c1", "7.5-24.5", self.HOLD)]))
        out = self.passes("package")
        self.assertIn("⚠️ c1 静止段 7.5-24.5s（17s）超过软阈值 8s", out)
        log = json.loads((self.p / "_gate/log/package.json").read_text(encoding="utf-8"))
        self.assertEqual(len(log["warnings"]), 1)
        report = subprocess.run([sys.executable, str(self.kit / "tools/gate.py"), "report", str(self.p)], capture_output=True, text=True).stdout
        self.assertIn("## 警告", report)
        self.assertIn("package：c1 静止段 7.5-24.5s", report)

    def test_static_reason_for_other_range_fails(self):
        self.env["FAKE_FRAMES"] = str(Env.root / "rhythm_still")
        self.put("_gate/review.md", self.review_text(holds=[("c1", "9.0-20.0", self.HOLD)]))
        self.fails("package", "写了理由")

    def test_static_reason_for_other_clip_fails(self):
        self.env["FAKE_FRAMES"] = str(Env.root / "rhythm_still")
        self.put("_gate/review.md", self.review_text(holds=[("c2", "7.5-24.5", self.HOLD)]))
        self.fails("package", "写了理由")

    def test_static_empty_reason_fails(self):
        self.env["FAKE_FRAMES"] = str(Env.root / "rhythm_still")
        self.put("_gate/review.md", self.review_text(holds=[("c1", "7.5-24.5", "")]))
        self.fails("package", "理由具体")

    def test_static_generic_reason_fails(self):
        self.env["FAKE_FRAMES"] = str(Env.root / "rhythm_still")
        self.put("_gate/review.md", self.review_text(holds=[("c1", "7.5-24.5", "这里节奏需要保持静止，这样效果更好，没问题")]))
        out = self.fails("package", "理由具体")
        self.assertIn("套话", out)

    def test_moving_packaging_has_no_static_warning(self):
        out = self.passes("package")
        self.assertIn("没有超过软阈值 8s 的静止段", out)
        self.assertNotIn("⚠️", out)

    def test_hold_reason_must_quote_the_passage(self):
        spoken = GATE.norm("所以这就是为什么我一直让你们做作品集")
        self.assertIn("没有引用", GATE.hold_reason_problem("大字已经立住，讲者正在解释原因，再加动作会分散注意", spoken))
        self.assertIn("套话", GATE.hold_reason_problem("做作品集这里保持静止画面效果更好", spoken))
        self.assertIsNone(GATE.hold_reason_problem("讲到「让你们做作品集」时大字刚立住，讲者盯着镜头解释原因，再加动作会把视线从脸上拉走", spoken))
        self.assertIn("不足", GATE.hold_reason_problem("停住更好", spoken))

    def test_static_runs_report_time_ranges(self):
        still, moved = bytes([0] * 4), bytes([255] * 4)
        runs = GATE.static_runs([still, still, still, moved, moved, moved, still], 4, 0.1)
        self.assertEqual(runs, [(7.5, 8.5), (9.0, 10.0)])

    def test_packaging_absent(self):
        self.env["FAKE_FRAMES"] = str(Env.root / "rhythm_blank")
        self.fails("package", "包装出现占比")

    def test_overcrowded(self):
        self.env["FAKE_FRAMES"] = str(Env.root / "rhythm_white")
        self.fails("package", "过满帧占比")

    def test_near_copy_of_case(self):
        source = next(KIT.glob("cases/01*/src/C1.tsx")).read_text(encoding="utf-8")
        self.put("src/C1.tsx", source)
        self.fails("package", "不是模板或案例的近似复制")

    def test_reuses_case_copy(self):
        self.put("src/C1.tsx", self.c1_source().replace("title", 'x="创业是事找人" title', 1))
        self.fails("package", "没有沿用案例文案")

    def test_no_specific_motif(self):
        self.put("src/C1.tsx", 'export const C1 = () => (<Clip n="c1" title={["标题一", "标题二", "title"]}><Appear from={1} to={2}><Card /></Appear></Clip>);\n')
        self.fails("package", "专属且反复出现的母题")

    def test_needs_two_rounds(self):
        shutil.rmtree(self.p / "_gate/rounds/round-2")
        self.fails("package", "审片至少 2 轮")

    def test_committed_round_tampered(self):
        with open(self.p / "_gate/rounds/round-1/round.md", "a", encoding="utf-8") as f:
            f.write("补写\n")
        self.fails("package", "记录未被改动")

    def test_src_changed_after_last_round(self):
        self.put("src/C1.tsx", self.c1_source() + "// 第三版\n")
        self.put("out/seq/sheet_c1_0.jpg", Env.root / "sheet2.jpg")
        self.age("_gate/review.md")
        self.fails("package", "最后一轮审的就是当前 src")


class RoundCommand(Case):
    def setUp(self):
        super().setUp()
        self.to("preview")
        self.passes("preview")
        self.put("_work/c1_subs.json", self.subs)
        self.put("src/C1.tsx", self.c1_source())
        self.fake_tsc(0)
        self.answer("package", CASE)
        for i in range(3):
            self.put(f"out/seq/c1/element-{i:02d}.jpeg", Env.root / "rhythm_good/element-000.jpeg")
        self.put("out/seq/sheet_c1_0.jpg", Env.root / "sheet.jpg")

    def begin_and_write(self, *args, **kw):
        self.assertEqual(self.round_cmd("begin", *args).returncode, 0)
        n = len(list((self.p / "_gate/rounds").glob("round-*")))
        (self.p / f"_gate/rounds/round-{n}/round.md").write_text(self.round_text(n, **kw), encoding="utf-8")
        return self.round_cmd("commit")

    def test_first_round_zero_defects(self):
        r = self.begin_and_write(defects=0)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("第一轮至少找出", r.stdout)

    def test_wrong_vision_code(self):
        self.assertEqual(self.round_cmd("begin").returncode, 0)
        state = json.loads((self.p / "_gate/rounds/round-1/open.json").read_text(encoding="utf-8"))
        c = state["codes"]["sheet_c1_0.jpg"]
        right = next(f"{i:02d}" for i in range(100) if hashlib.sha256((c["salt"] + f"{i:02d}").encode()).hexdigest() == c["sha256"])
        wrong = "00" if right != "00" else "01"
        (self.p / "_gate/rounds/round-1/round.md").write_text(self.round_text(1, codes=wrong), encoding="utf-8")
        r = self.round_cmd("commit")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("视觉码", r.stdout)

    def test_no_image_tool_stops(self):
        r = self.begin_and_write(tool="无")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("停下告诉使用者", r.stdout)

    def test_next_round_requires_src_change(self):
        self.assertEqual(self.begin_and_write().returncode, 0)
        r = self.round_cmd("begin")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("src 相对上一轮有改动", r.stdout)

    def test_next_round_requires_new_sheets(self):
        self.assertEqual(self.begin_and_write().returncode, 0)
        self.put("src/C1.tsx", self.c1_source() + "// 改过\n")
        r = self.round_cmd("begin")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("联系表是新渲染的", r.stdout)

    def test_final_cannot_be_first(self):
        r = self.round_cmd("begin", "--final")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("最终轮至少", r.stdout)

    def test_final_needs_comparison(self):
        self.assertEqual(self.begin_and_write().returncode, 0)
        self.put("src/C1.tsx", self.c1_source() + "// 改过\n")
        self.put("out/seq/sheet_c1_0.jpg", Env.root / "sheet2.jpg")
        r = self.begin_and_write("--final", defects=0, compare=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("对比写了版式", r.stdout)
        self.assertTrue((self.p / "_gate/rounds/round-2/compare.jpg").is_file())

    def test_stamped_sheet_is_readable_image(self):
        self.assertEqual(self.round_cmd("begin").returncode, 0)
        size, contrast = GATE.image_info(self.p / "_gate/rounds/round-1/look/sheet_c1_0.jpg")
        self.assertEqual(size, (2916, 1600))
        self.assertGreater(contrast, 30)


class Report(Case):
    def report(self):
        return subprocess.run([sys.executable, str(self.kit / "tools/gate.py"), "report", str(self.p)], capture_output=True, text=True)

    def test_incomplete_cannot_claim_done(self):
        self.passes("plan")
        r = self.report()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("未完成", r.stdout)
        self.assertIn("没有验证的部分", r.stdout)

    def test_lists_failures(self):
        self.put("_gate/plan.md", self.plan_text(title="TODO"))
        self.gate("plan")
        r = self.report()
        self.assertIn("plan：", r.stdout)
        self.assertNotEqual(r.returncode, 0)

    def test_complete_report(self):
        self.to("export")
        self.passes("export", *self.final())
        r = self.report()
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("全部阶段通过", r.stdout)
        self.assertIn("第 2 轮", r.stdout)
        self.assertIn("final.mp4", r.stdout)
        self.assertTrue((self.p / "_gate/report.md").is_file())

    def test_tampered_stamp_shows_failed(self):
        self.to("export")
        self.passes("export", *self.final())
        path = self.p / "_gate/cut.json"
        stamp = json.loads(path.read_text(encoding="utf-8"))
        stamp["passed_at"] = "x"
        stamp["files"]["_cut/qa.json"] = "0" * 64
        path.write_text(json.dumps(stamp), encoding="utf-8")
        r = self.report()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("未完成", r.stdout)


class ExportStage(Case):
    def setUp(self):
        super().setUp()
        self.to("export")

    def test_pass(self):
        out = self.passes("export", *self.final())
        self.assertIn("音画偏移", out)
        stamp = json.loads((self.p / "_gate/export.json").read_text(encoding="utf-8"))
        self.assertIn("c1", stamp["outputs"])

    def test_av_measure_does_not_modify_file(self):
        args = self.final("late.mp4")
        before = Path(args[1]).read_bytes()
        self.gate("export", *args)
        self.assertEqual(before, Path(args[1]).read_bytes())

    def test_missing_confirmation(self):
        (self.p / "_gate/user_confirmed_export.txt").unlink()
        self.fails("export", "user_confirmed_export.txt", *self.final())

    def test_wrong_lufs(self):
        self.fails("export", "响度", *self.final("quiet.mp4"))

    def test_av_offset(self):
        self.fails("export", "音画偏移", *self.final("late.mp4"))

    def test_wrong_size(self):
        self.fails("export", "分辨率", *self.final("small.mp4"))

    def test_frame_count(self):
        target = self.p / "final.mp4"
        sh("ffmpeg", "-v", "error", "-y", "-i", Env.root / "good.mp4", "-frames:v", "60", "-c:v", "copy", "-c:a", "copy", target)
        self.age("final.mp4")
        self.fails("export", "帧数", "--mp4", str(target))

    def test_wrong_color(self):
        target = self.p / "final.mp4"
        sh("ffmpeg", "-v", "error", "-y", "-i", Env.root / "good.mp4", "-vf", "setparams=colorspace=smpte170m:color_primaries=smpte170m:color_trc=smpte170m", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "copy", target)
        self.age("final.mp4")
        self.fails("export", "BT.709", "--mp4", str(target))

    def test_corrupt_file(self):
        target = self.p / "final.mp4"
        data = bytearray((Env.root / "good.mp4").read_bytes())
        start = len(data) // 3
        data[start:start + 200000] = random.Random(7).randbytes(200000)
        target.write_bytes(data)
        self.age("final.mp4")
        self.fails("export", "解码", "--mp4", str(target))

    def test_truncated_file(self):
        target = self.p / "final.mp4"
        data = (Env.root / "good.mp4").read_bytes()
        target.write_bytes(data[:len(data) // 2])
        self.age("final.mp4")
        self.fails("export", "❌", "--mp4", str(target))

    def test_mp4_older_than_confirmation(self):
        args = self.final()
        os.utime(args[1], (BASE, BASE))
        self.fails("export", "成片晚于", *args)

    def test_package_changed(self):
        self.put("src/C1.tsx", (self.p / "src/C1.tsx").read_text(encoding="utf-8") + "// 改过\n")
        self.fails("export", "文件改过", *self.final())


class Integrity(Case):
    def test_rerun_same_input_keeps_downstream(self):
        self.to("preview")
        self.passes("preview")
        self.passes("cut")
        self.passes("preview")

    def test_redo_earlier_stage_with_changes_invalidates_later(self):
        self.to("preview")
        self.passes("preview")
        self.put("_gate/plan.md", self.plan_text() + "\n补充说明一行内容\n")
        self.passes("plan")
        self.fails("preview", "上一阶段戳记有效：cut")

    def test_edited_gate_invalidates_stamps(self):
        self.passes("plan")
        with open(self.kit / "tools/gate.py", "a", encoding="utf-8") as f:
            f.write("\n# edited\n")
        self.fails("cut", "gate.py 已变化")

    def test_modified_gate_in_git_is_rejected(self):
        sh("git", "-C", self.kit, "init", "-q")
        sh("git", "-C", self.kit, "add", ".")
        sh("git", "-C", self.kit, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "base")
        self.passes("plan")
        with open(self.kit / "tools/gate.py", "a", encoding="utf-8") as f:
            f.write("\n# edited\n")
        self.fails("plan", "闸门完整性")


PIP_SCENE = """import React from "react";
import { Seg, Chain } from "../speechkit";
import { Card } from "../pipkit";
const Ledger: React.FC<{ tag: string }> = ({ tag }) => <div>{tag}</div>;
export const Ch01: React.FC = () => (
  <>
    <Seg from={0.6} to={1.6}><Card img="img/a.png" kind="icon" cx={540} cy={860} w={320} at={0.6} name="面试" role="value" /><Ledger tag="价值" /></Seg>
    <Seg from={1.7} to={2.5}><Chain at={1.7} items={["信任", "关键"]} /><Ledger tag="信任" /></Seg>
  </>
);
"""
PIP_AROLL = 'export const AROLL_TRACK: [number, ModeName][] = [\n  [0, "FULL"],\n  [0.5, "PIP"],\n  [2.6, "FULL"],\n];\n'
PIP_MAIN = 'import { Ch01 } from "./scenes/Ch01";\nexport const Main = () => <Ch01 />;\n'
PIP_BOARD = """## 分镜
| 时间 | 口播 | 形态 | 画面 | 母题 | 画面比耳朵多给了什么 |
|---|---|---|---|---|---|
| 0.0-0.4 | 面试不是考试 | FULL | 人物全屏，镜头从近景落到半身 | 账本 | 先让观众看清是谁在下判断 |
| 0.7-1.5 | 你要讲出价值 | PIP | 人缩进圆窗，中间翻开一本账本 | 账本 | 把抽象的价值变成能记账的东西 |
| 1.8-2.4 | 得到对方信任 | PIP | 账本两页之间连出一条关系线 | 账本 | 补上双方的关系是怎么建立的 |
"""


class PipGate(Case):
    """圆窗关系图的 package 路径：用合成媒体和假 Remotion，字体、输入、分镜和节奏都走真实检查。"""
    frames_dir = "rhythm_pip_good"

    def setUp(self):
        super().setUp()
        pack = "skills/pip-board-viz"
        rels = list(GATE.PIP_RECEIPT_DOCS) + [f"{pack}/scripts/check_input.py", f"{pack}/scripts/font_check.py", f"{pack}/assets/template/qa.mjs",
                                              f"{pack}/assets/template/src/ARoll.tsx", f"{pack}/assets/template/src/scenes/Example.tsx", f"{pack}/assets/fonts/Cherolina.otf"]
        rels += [str(f.relative_to(KIT)) for f in KIT.glob("cases/pip-board/0*/src/scenes/*.tsx")]
        for rel in rels:
            (self.kit / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(KIT / rel, self.kit / rel)
        mini = self.kit / "cases/pip-board" / CASE / "src"
        (mini / "scenes").mkdir(parents=True)
        (mini / "scenes/Ch01.tsx").write_text("export const Mini = () => <div>圆窗对照案例的一段镜头代码，用来测试并排对比</div>;\n", encoding="utf-8")
        (mini / "config.ts").write_text("export const DURATION_FRAMES = 30;\n", encoding="utf-8")
        self.env["FAKE_FRAMES"] = str(Env.root / self.frames_dir)
        self.put("src/pipkit.tsx", "export const Card = () => null;\n")
        self.style("pip-board")

    def style(self, name):
        r = subprocess.run([sys.executable, str(self.kit / "tools/gate.py"), "style", str(self.p), name], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.age("_gate/style.json")

    def write_fonts(self):
        chars = set()
        for f in list((self.p / "src").rglob("*.ts*")) + [self.p / "_work/subtitles.json", self.p / "src/title.json"]:
            chars |= {c for c in f.read_text(encoding="utf-8") if ord(c) > 0x2e80}
        for name in ("houzun.woff2", "sub_cn.woff2"):
            font = self.p / "public/fonts" / name
            font.parent.mkdir(parents=True, exist_ok=True)
            make_font(font, "".join(chars), "woff2")
            self.age(f"public/fonts/{name}")

    def write_qa(self, sheet="pip_sheet.jpg"):
        frames = [0, 60, 89]
        for f in frames:
            self.put(f"_work/qa/{f:05d}.jpg", Env.root / "pip_frame.jpg")
        self.put("_work/qa/manifest.json", {"comp": "Main", "frames": frames})
        self.put("_work/qa/sheet_00.jpg", Env.root / sheet)

    def package_files(self):
        self.put("public/aroll.mp4", Env.root / "good.mp4")
        self.put("_work/tokens.txt", "".join(f"{z}|{s[0]}\n" for z, s in zip(ZH, self.subs)))
        self.put("_work/subtitles.json", [{"start": s[0], "end": s[1], "zh": s[2], "en": ""} for s in self.subs])
        self.put("src/config.ts", "export const DURATION_FRAMES = 90;\n")
        self.put("src/title.json", {"l1": "面试不是", "l2": "考试", "en": "interview"})
        self.put("src/Root.tsx", '<Composition id="A-气口预览" /><Composition id="Main" />\n')
        self.put("src/Main.tsx", PIP_MAIN)
        self.put("src/ARoll.tsx", PIP_AROLL)
        self.put("src/scenes/Ch01.tsx", PIP_SCENE)
        self.put("qa.mjs", (self.kit / "skills/pip-board-viz/assets/template/qa.mjs").read_text(encoding="utf-8"))
        self.put("public/fonts/Cherolina.otf", Env.root / "Cherolina.otf")
        self.write_fonts()
        self.fake_tsc(0)
        self.put("_gate/storyboard.md", PIP_BOARD)
        self.answer("package", CASE)
        self.write_qa()
        self.do_round(defects=1)
        self.put("src/scenes/Ch01.tsx", PIP_SCENE + "// 第二版：账本换到台词落点\n")
        self.write_fonts()
        self.write_qa("pip_sheet2.jpg")
        self.do_round(defects=0, final=True)
        self.put("_gate/review.md", "### sheet_00.jpg\n检查：圆窗没有压住名字，账本居中，字幕安全\n修复：无\n")

    def round_text(self, n, defects=1, tool="Codex 图片查看", codes=None, compare=True):
        text = super().round_text(n, defects, tool, codes, compare)
        return text.replace("out/seq/c1/element-00.jpeg", "_work/qa/00000.jpg").replace("字压到头顶", "圆窗压到名字")

    def refresh(self):
        self.write_fonts()
        self.write_qa("pip_sheet2.jpg")
        self.age("_gate/review.md")


class PipPackage(PipGate):
    def setUp(self):
        super().setUp()
        self.to("package")

    def test_pass_records_style(self):
        self.passes("package")
        stamp = json.loads((self.p / "_gate/package.json").read_text(encoding="utf-8"))
        self.assertEqual(stamp["style"], "pip-board")
        self.assertEqual(json.loads((self.p / "_gate/plan.json").read_text(encoding="utf-8"))["style"], "pip-board")

    def test_export_pass(self):
        self.passes("package")
        self.put("_gate/user_confirmed_export.txt", "导出吧")
        self.passes("export", *self.final())

    def test_style_change_invalidates_chain(self):
        self.style("behind-word")
        self.fails("package", "上一阶段戳记有效：plan")

    def test_style_file_deleted_invalidates_chain(self):
        (self.p / "_gate/style.json").unlink()
        self.fails("package", "上一阶段戳记有效：plan")

    def test_input_wrong_size(self):
        self.put("public/aroll.mp4", Env.root / "small.mp4")
        self.fails("package", "输入契约")

    def test_input_loud_peak(self):
        hot = self.tmp / "hot.mp4"
        sh("ffmpeg", "-v", "error", "-y", "-i", Env.root / "good.mp4", "-map", "0:v", "-map", "0:a", "-c:v", "copy", "-af", "volume=8dB,alimiter=limit=0.999:level=disabled", "-c:a", "aac", "-b:a", "192k", hot)
        self.put("public/aroll.mp4", hot)
        self.fails("package", "口播真峰值")

    def test_subtitles_differ_from_cut(self):
        self.put("_work/subtitles.json", [{"start": s[0], "end": s[1], "zh": s[2] + "改", "en": ""} for s in self.subs])
        self.refresh()
        self.fails("package", "确认版气口")

    def test_frames_mismatch(self):
        self.put("src/config.ts", "export const DURATION_FRAMES = 88;\n")
        self.refresh()
        self.fails("package", "口播帧数")

    def test_template_example_left(self):
        self.put("src/scenes/Example.tsx", "export const Example = () => null;\n")
        self.refresh()
        self.fails("package", "模板示例已删除")

    def test_scene_not_mounted(self):
        self.put("src/Main.tsx", "export const Main = () => null;\n")
        self.refresh()
        self.fails("package", "挂到 Main")

    def test_template_track(self):
        track = re.search(r"export const AROLL_TRACK.*?\n\];\n", (KIT / "skills/pip-board-viz/assets/template/src/ARoll.tsx").read_text(encoding="utf-8"), re.S).group(0)
        self.put("src/ARoll.tsx", track)
        self.refresh()
        self.fails("package", "AROLL_TRACK 已按本片重写")

    def test_pip_without_relation_beat(self):
        self.put("src/scenes/Ch01.tsx", 'export const Ch01 = () => <Seg from={0.6} to={2.5}><div>只有一行字</div></Seg>;\n')
        self.refresh()
        self.fails("package", "结构有效")

    def test_pip_window_without_event(self):
        self.put("src/ARoll.tsx", PIP_AROLL.replace("[2.6,", "[2.8,").replace("[0.5,", "[2.7,"))
        self.put("src/scenes/Ch01.tsx", PIP_SCENE.replace("from={0.6}", "from={0.1}").replace("at={0.6}", "at={0.1}").replace("from={1.7}", "from={0.2}").replace("at={1.7}", "at={0.2}"))
        self.refresh()
        self.fails("package", "没有画面事件")

    def test_copy_of_case_scene(self):
        case = sorted(KIT.glob("cases/pip-board/01*/src/scenes/*.tsx"))[0]
        self.put("src/scenes/Ch01.tsx", case.read_text(encoding="utf-8").replace("Ch04", "Ch01"))
        self.refresh()
        self.fails("package", "不是模板或案例的近似复制")

    def test_storyboard_mode_mismatch(self):
        self.put("_gate/storyboard.md", PIP_BOARD.replace("| 0.7-1.5 | 你要讲出价值 | PIP", "| 0.7-1.5 | 你要讲出价值 | FULL"))
        self.refresh()
        self.fails("package", "分镜形态")

    def test_storyboard_without_motif(self):
        self.put("_gate/storyboard.md", PIP_BOARD.replace("| 账本 |", "| 无 |"))
        self.refresh()
        self.fails("package", "贯穿")

    def test_font_missing(self):
        make_font(self.p / "public/fonts/sub_cn.woff2", "面试", "woff2")
        self.age("public/fonts/sub_cn.woff2")
        self.write_qa("pip_sheet2.jpg")
        self.age("_gate/review.md")
        self.fails("package", "font_check")

    def test_tsc_failure(self):
        self.fake_tsc(1)
        self.fails("package", "tsc 通过")

    def test_qa_gap(self):
        self.put("_work/qa/manifest.json", {"comp": "Main", "frames": [0]})
        self.fails("package", "QA 帧覆盖全片")

    def test_qa_script_edited(self):
        self.put("qa.mjs", "// 改过\n")
        self.fails("package", "qa.mjs 与风格包一致")

    def test_sheet_stale(self):
        self.age("src/scenes/Ch01.tsx")
        self.fails("package", "比 src 和包装数据新")

    def test_sheet_fake_blank(self):
        self.put("_work/qa/sheet_00.jpg", Env.root / "pip_blank.jpg")
        self.age("_gate/review.md")
        self.fails("package", "真实联系表")

    def test_rounds_required(self):
        shutil.rmtree(self.p / "_gate/rounds")
        self.fails("package", "审片至少")

    def test_rhythm_static_needs_reason(self):
        self.env["FAKE_FRAMES"] = str(Env.root / "rhythm_pip_still")
        out = self.fails("package", "main 静止段 7.5-24.5s")
        self.assertIn("软阈值 7s，board", out)

    def test_rhythm_static_with_reason_is_warning(self):
        self.env["FAKE_FRAMES"] = str(Env.root / "rhythm_pip_still")
        self.put("_gate/review.md", self.review_text("sheet_00.jpg", holds=[("main", "7.5-24.5", "账本摊开后讲者逐条念数字，镜头停在账本上才看得清每一行")]))
        out = self.passes("package")
        self.assertIn("⚠️ main 静止段 7.5-24.5s", out)

    def test_rhythm_static_generic_reason_fails(self):
        self.env["FAKE_FRAMES"] = str(Env.root / "rhythm_pip_still")
        self.put("_gate/review.md", self.review_text("sheet_00.jpg", holds=[("main", "7.5-24.5", "这段画面应该保持不动，风格如此")]))
        self.fails("package", "理由具体")

    def test_english_partly_filled_fails(self):
        rows = json.loads((self.p / "_work/subtitles.json").read_text(encoding="utf-8"))
        rows[0]["en"] = "An interview is not a test"
        self.put("_work/subtitles.json", rows)
        self.refresh()
        self.fails("package", "要么每条都有")

    def test_english_all_filled_checks_glossary(self):
        rows = json.loads((self.p / "_work/subtitles.json").read_text(encoding="utf-8"))
        for row, en in zip(rows, EN):
            row["en"] = en
        self.put("_work/subtitles.json", rows)
        self.refresh()
        self.glossary(("加值", "价值", "worth"))
        self.fails("package", "的英文用了 worth")

    def test_rhythm_empty(self):
        self.env["FAKE_FRAMES"] = str(Env.root / "rhythm_pip_empty")
        self.fails("package", "包装出现占比")

    def test_rhythm_crowded(self):
        self.env["FAKE_FRAMES"] = str(Env.root / "rhythm_pip_full")
        self.fails("package", "过满帧占比")


class PipStyle(PipGate):
    def test_undeclared_pip_project_fails_plan(self):
        (self.p / "_gate/style.json").unlink()
        self.fails("plan", "圆窗工程已声明风格")

    def test_behind_declaration_on_pip_template_fails(self):
        self.style("behind-word")
        self.fails("plan", "与工程模板一致")

    def test_invalid_declaration_fails(self):
        self.put("_gate/style.json", {"style": "other"})
        self.fails("plan", "内容有效")

    def test_receipt_uses_pip_docs_and_cases(self):
        self.passes("plan")
        out = subprocess.run([sys.executable, str(self.kit / "tools/gate.py"), "receipt", str(self.p), "package", "--case", CASE], capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("skills/pip-board-viz/references/motifs.md", out.stdout)
        self.assertIn(f"cases/pip-board/{CASE}/src/scenes/Ch01.tsx", out.stdout)

    def test_receipt_rejects_behind_case(self):
        self.passes("plan")
        out = subprocess.run([sys.executable, str(self.kit / "tools/gate.py"), "receipt", str(self.p), "package", "--case", "01-1104-创业是事找人"], capture_output=True, text=True)
        self.assertEqual(out.returncode, 2, out.stdout + out.stderr)


class BehindStyle(Case):
    def test_undeclared_defaults_to_behind(self):
        self.passes("plan")
        self.assertEqual(json.loads((self.p / "_gate/plan.json").read_text(encoding="utf-8"))["style"], "behind-word")

    def test_late_pip_declaration_breaks_chain(self):
        self.passes("plan")
        (self.p / "_gate/style.json").write_text('{"style": "pip-board"}\n', encoding="utf-8")
        self.fails("cut", "风格声明和戳记不一致")

    def test_static_is_soft_named_threshold_per_style(self):
        self.assertEqual((GATE.BEHIND_STATIC_SOFT, GATE.PIP_STATIC_SOFT_BOARD, GATE.PIP_STATIC_SOFT_SPEECH), (8.0, 7.0, 12.0))
        source = (KIT / "tools/gate.py").read_text(encoding="utf-8")
        for name in ("BEHIND_STATIC_SOFT", "PIP_STATIC_SOFT_BOARD", "PIP_STATIC_SOFT_SPEECH"):
            self.assertEqual(len(re.findall(rf"^{name} = ", source, re.M)), 1)
        self.assertFalse(hasattr(GATE, "STATIC_MAX"))
        self.assertNotIn('m["static"] <=', source)     # 静止时长不再有硬门槛


class Glossary(unittest.TestCase):
    """术语表只改字幕显示：分词文字和时间一个都不能动。"""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(KIT / "skills/remotion-cut/scripts"))
        import rc_common
        import rc_finalize
        import rc_ingest
        cls.common, cls.ingest, cls.finalize = rc_common, rc_ingest, rc_finalize

    @staticmethod
    def tokens(*words):
        out, at = [], 0.0
        for wid, word in enumerate(words):
            parts = [word] if word.isascii() else list(word)
            for part in parts:
                out.append({"t": part, "s": round(at, 2), "e": round(at + 0.2, 2), "w": wid, "punct": ""})
                at += 0.2
        return out

    def test_default_entry_fixes_every_occurrence(self):
        tokens = self.tokens("做", "作品级", "的", "时候", "作品级", "要", "好")
        before = json.dumps(tokens, ensure_ascii=False)
        shows = self.common.glossary_shows(tokens)
        self.assertEqual(sorted(shows.values()), ["集", "集"])
        self.assertEqual([tokens[i]["t"] for i in shows], ["级", "级"])
        self.assertEqual(json.dumps(tokens, ensure_ascii=False), before)

    def test_skeleton_writes_display_only_edit(self):
        tokens = self.tokens("我", "让", "你们", "做", "作品级")
        script = self.ingest.skeleton([tokens], self.common.glossary_shows(tokens))
        self.assertIn("作|品|级{集}", script)
        folder = Path(tempfile.mkdtemp(prefix="gate-glossary-"))
        try:
            (folder / "script.txt").write_text(script, encoding="utf-8")
            rows, err = GATE.parse_script(folder / "script.txt", tokens)
        finally:
            shutil.rmtree(folder, ignore_errors=True)
        self.assertIsNone(err)
        self.assertEqual("".join(t["t"] for t in rows[0]), "我让你们做作品级")      # 音频对应的词没变
        self.assertEqual("".join(t["show"] for t in rows[0]), "我让你们做作品集")   # 字幕显示改了
        self.assertTrue(all(t["keep"] for t in rows[0]))

    def test_reading_transcript_is_fixed_across_line_breaks(self):
        tokens = self.tokens("看到", "这套", "作品级", "的", "力量")
        lines = [tokens[:6], tokens[6:]]       # 「作品」和「级」被断到两行
        text = self.ingest.lines_tsv(lines, self.common.glossary_shows(tokens))
        self.assertEqual([row.split("\t")[2] for row in text.splitlines()], ["看到这套作品", "集的力量"])

    def test_different_length_puts_word_on_first_token(self):
        tokens = self.tokens("用", "克劳德", "写")
        shows = self.common.glossary_shows(tokens, [("克劳德", "Claude", "")])
        self.assertEqual(shows, {1: "Claude", 2: "", 3: ""})

    def test_term_inside_ascii_token_is_left_alone(self):
        tokens = self.tokens("openai", "很", "强")
        self.assertEqual(self.common.glossary_shows(tokens, [("open", "Open", "")]), {})

    def test_glossary_file_comments_and_blank_lines(self):
        folder = Path(tempfile.mkdtemp(prefix="gate-glossary-"))
        try:
            (folder / "g.tsv").write_text("# 注释\n\n作品级\t作品集\tportfolio\n同词\t同词\n只有一列\n错\t对  # 行尾注释\n", encoding="utf-8")
            self.assertEqual(self.common.load_glossary(folder / "g.tsv"), [("作品级", "作品集", "portfolio"), ("错", "对", "")])
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    def test_qa_text_uses_same_glossary(self):
        self.assertEqual(self.common.apply_glossary_text("做作品级的时候"), "做作品集的时候")

    def test_finalize_clears_english_only_where_chinese_changed(self):
        old = [{"start": 0, "end": 1, "zh": "做作品级", "en": "Build work level"}, {"start": 1, "end": 2, "zh": "我就不留了", "en": "I will not keep you"}]
        rows, cleared = self.finalize.carry_english(old, [[0, 1, "做作品集"], [1, 2, "我就不留了"]])
        self.assertEqual([r["en"] for r in rows], ["", "I will not keep you"])
        self.assertEqual(cleared, 1)


class PipCalibration(unittest.TestCase):
    def test_all_cases_pass_layout_rules(self):
        cases = sorted(KIT.glob("cases/pip-board/0*"))
        self.assertEqual(len(cases), 5)
        layouts = {}
        for case in cases:
            track = GATE.pip_track((case / "src/ARoll.tsx").read_text(encoding="utf-8"))
            dur = GATE.pip_config_frames(case) / GATE.FPS
            code = "\n".join(f.read_text(encoding="utf-8") for f in sorted((case / "src/scenes").glob("*.tsx")))
            layouts[case.name[:2]], problems = GATE.pip_layout_problems(track, dur, code)
            self.assertEqual(problems, [], case.name)
        self.assertEqual(layouts, {"01": "board", "02": "board", "03": "board", "04": "speech", "05": "speech"})

    def test_cases_are_not_flagged_as_copies_of_each_other(self):
        scenes = [GATE.shingles(GATE.code_tokens("\n".join(f.read_text(encoding="utf-8") for f in sorted(c.glob("src/scenes/*.tsx"))))) for c in sorted(KIT.glob("cases/pip-board/0*"))]
        for i, a in enumerate(scenes):
            for b in scenes[i + 1:]:
                self.assertLess(len(a & b) / len(a | b), GATE.SIM_JACCARD)
                self.assertLess(len(a & b) / len(a), GATE.SIM_CONTAIN)


if __name__ == "__main__":
    unittest.main()
