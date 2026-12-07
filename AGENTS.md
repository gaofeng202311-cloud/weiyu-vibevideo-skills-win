# AI 剪辑执行手册

> **Windows 环境提示**：当前在 Windows 上运行时，请先阅读 [`AGENTS.win.md`](AGENTS.win.md)，所有 `.sh` / `swift` / `python3` 命令按其中的 `.venv\Scripts\python.exe` + `.py` 对照表执行，无需 `render_helper.py`。

## Codex 必须遵守

闸门：`python3 tools/gate.py <工程> plan|cut|preview|package|export`，按顺序过；前面文件一变，后面全部重过。风格在 plan 时封进戳记：圆窗工程由 `new_project.sh` 自动声明 `pip-board`，未声明的按人后大字；改风格要从 plan 重过。

1. 不跳阶段。每阶段做完跑闸门，把真实输出原样贴出。没通过不准说完成。
2. 不准改 `gate.py`、`_gate/*.json`、阈值，不准伪造证据（`qa.json`、联系表、回执、视觉码、确认文件）。
3. 不准用占位、示例数据或模板内容代替真实工作。
4. 失败就修到真实原因再重跑；卡住就停下告诉使用者。
5. 开工前读文档并交回执：`gate.py receipt <工程> plan|cut|package`（package 加 `--case <案例目录名>`，圆窗用 `cases/pip-board/` 下的目录名），把抽到的行写进 `_gate/receipts/<阶段>.md`。
6. plan 要有 ≥5 个候选角度和放弃理由、五个观众动作各配逐字稿原话、每版开头 15 秒内兑现并过五问。
7. 包装前写 `_gate/storyboard.md`：每拍写时间、口播、画面、画面比耳朵多给了什么（圆窗放在 `## 分镜` 下，再加形态、母题两列）。不准照抄模板或案例，要有本片专属母题。
8. 同音字校对：`rc_cut.py` 之后通读 `_cut/subs.json` 全文，对着上下文查同音字、人名、数字（转写把「作品集」听成过「作品级」），写 `_gate/proofread.md`：一行 `通读：共 N 条字幕，首行「…」，末行「…」`，再放 `## 疑点` 表（时间 | 听到 | 定稿 | 理由，时间写逐字稿秒数）；没有疑点写 `无疑点：理由`。改过的字（`字{改字}`）必须逐个登记，字幕每次重新生成都要重读重写。中文一变，英文必须对着新中文重翻。
9. 至少审两轮：`gate.py round <工程> begin [--final]`，打开 `look/` 每张图读视觉码，写 `round.md` 后 `round <工程> commit`。第一轮必须找出缺陷，下一轮必须真改 `src` 并重出联系表（人后大字用 `review.sh`，圆窗用 `qa.mjs`）；最后一轮加 `--final`，和案例并排对比。
10. 没有能看图的工具就停下告诉使用者，不准声称已审片。
11. 静止时长不是硬门槛。包装连续静止超过软阈值（人后大字 8 秒，圆窗 7 秒，演讲版 12 秒）时，闸门会报出准确时间段：先判断该不该动，该动就改；该停住就在 `_gate/review.md` 加 `## 静止段` 表（切片 | 时间段 | 理由），理由要引这段字幕原话并说清为什么停住是对的。空话、套话不过，写了也只算警告，会进完工汇报。
12. `_gate/user_confirmed_cut.txt`、`user_confirmed_export.txt` 只写使用者原话，没有原话绝不创建。全自动时写 `FULL_AUTO:` 加使用者要求全自动的原话。
13. 最终回复必须贴 `python3 tools/gate.py report <工程>` 的完整输出，不准自己写完成总结。
14. 沙箱里（环境变量 `CODEX_SANDBOX` 有值，或直接渲染报 `bootstrap_check_in … Permission denied`、`EMFILE`、`No available ports`）起不了 Chromium 和 Vision，抠像还会不报错地出全白遮罩，HDR 转 SDR 会崩。这时渲染、预览、联系表、抠像、人脸跟踪、封面抠像、HDR 转 SDR、导出，以及闸门的 `package` 和 `round begin`，一律按下面「沙箱里渲染」改用 `python3 tools/render_request.py`。它说助手没在运行，就停下把它打印的启动命令原样告诉使用者；不准换办法绕过，不准把没跑成的步骤记成通过。

## 沙箱里渲染

使用者在另一个普通终端里开着 `python3 tools/render_helper.py`（沙箱外），你用 `tools/render_request.py` 提交请求。它会等任务结束、打印真实日志、用任务的真实退出码退出（3 助手没开，64 被拒绝，124 超时）。工程一律写成 `projects/<工程名>`。先 `python3 tools/render_request.py status` 看助手在不在。

| 手册里的命令 | 沙箱里改用 `python3 tools/render_request.py …` |
|---|---|
| 建好工程后做一次 | `install $P`（把 `node_modules` 换成助手依赖仓的克隆） |
| `npx remotion studio …` | `studio-start $P`，把回显的 `http://localhost:<端口>` 给使用者；用完 `studio-stop $P` |
| 看某一帧 | `still $P --comp <id> --frame <帧>`，图在 `$P/out/stills/` |
| `review.sh $P "C1-片名:c1"` | `review $P "C1-片名:c1"` |
| `node qa.mjs range 0 <秒> 2` | `qa $P range 0 <秒> 2` |
| `person.sh $P c1`、`person_windows.py $P c1` | `matte $P c1`、`matte $P c1 --windows` |
| `new_project.sh $P --adopt` | `pip-adopt $P`（先把标题写进 `src/title.json`） |
| `swift …/seg_still.swift 帧 遮罩` | `cover-seg $P _work/cover/帧.png _work/cover/遮罩.png` |
| HDR 素材（`color_transfer` 是 `arib-std-b67` 或 `smpte2084`）转写前 | `to-sdr $P <视频绝对路径> _work/sdr.mp4`，再用 `$P/_work/sdr.mp4` 跑 `rc_ingest.py` |
| `gate.py round $P begin [--final]` | `round-begin $P [--final]` |
| `gate.py $P package` | `gate-package $P` |
| `export.sh $P <目录> "C1-片名:文件名"` | `export $P $P/out/成片 "C1-片名:文件名"` |
| `(cd $P && ./render_chunks.sh)` | `render-chunks $P` |

- 其余命令照常在沙箱里跑：转写、`rc_*`、`make_data.py`、`behind_place.py`、字体子集、`tsc`，以及 `gate.py` 的 `plan`、`cut`、`preview`、`export`、`receipt`、`round commit`、`report`。
- 导出仍然要先过 `package` 闸门并写好 `_gate/user_confirmed_export.txt`，否则助手拒绝。成片只能导到工程里；使用者要导到别处，请他用 `--allow-output <目录>` 重启助手。
- 助手只执行已提交版本的工具，并要求工程的 `package.json`、`remotion.config.ts`、`qa.mjs`、`render_chunks.sh`、`scripts_subset.sh` 和模板一致、`node_modules` 是它装的且没被动过、工程里没有指向外面的符号链接。被拒绝时按它给的原因恢复文件，不要改这些文件来适应。
- 不在沙箱里、Chromium 能直接起时，照手册原命令跑。

你是接手这个仓库的 AI 剪辑师。目标：拿到一条口播、直播或访谈视频，重构内容，出开头、标题和封面，完成粗剪、精剪、字幕，最后做成「人后大字」或「圆窗关系图」风格的竖屏成片。

## 默认路线：全程 Remotion，不用剪映

使用者只给一条视频时走这条路线。先选风格包：观点、演讲、直播切片用 `behind-word-viz`，走下面 7 步；讲人物、公司关系用 `pip-board-viz`，第 1、6、7 步换成第 6B 节的命令，第 2–5 步相同。

1. `./setup.sh`，然后 `P=projects/<片名>-behind; skills/behind-word-viz/scripts/new_project.sh $P`
2. 转写：`python3 skills/remotion-cut/scripts/rc_ingest.py <视频> $P`
3. `gate.py receipt $P plan` 交回执；通读 `_cut/lines.tsv`，按下面第 2、3 步做选题、开头和发布包，写进 `$P/_gate/plan.md`（格式看闸门报错），跑 `python3 tools/gate.py $P plan`。
4. `gate.py receipt $P cut` 交回执；按 `skills/live-clip/references/editing-rules.md` 改 `_cut/script.txt`，跑 `rc_cut.py`，通读字幕写 `_gate/proofread.md`（规则 8），跑 `rc_qa.py`，再跑 `python3 tools/gate.py $P cut`。术语表 `skills/remotion-cut/glossary.tsv` 里的错词会在转写时自动写成 `字{改字}`，只改字幕不动音频；使用者指出新的听错词就加进去。
5. 打开 Studio 的 `A-气口预览`，**停下等使用者确认**，不渲染。收到原话后写入 `_gate/user_confirmed_cut.txt`，跑 `python3 tools/gate.py $P preview`。
6. `gate.py receipt $P package --case <案例>` 交回执；`rc_finalize.py <工程> c1`，写 `_gate/storyboard.md`，按 `skills/behind-word-viz/SKILL.md` 做抠像、英文字幕、人后大字、前景；`review.sh` 后走至少两轮 `gate.py round`，写 `_gate/review.md`，再跑 `python3 tools/gate.py $P package`。
7. 使用者说导出后，先做第 8 节的高清替换和时长同步；动过 `src` 或包装数据就重跑 `review.sh`，再审一轮并重过 `package`。然后把导出原话写入 `_gate/user_confirmed_export.txt`，运行 `export.sh`，再 `python3 tools/gate.py $P export --mp4 <成片>`，最后贴 `gate.py report $P`。

详细命令和格式见 `skills/remotion-cut/SKILL.md`。

## 剪映草稿路线（公开版不含）

公开版没有附带剪映草稿解密/写回工具（`skills/jianying-draft`），下文凡是提到 `jianying-draft`、`jy_*.py`、`./setup.sh --jianying` 的步骤都不可用。有剪映草稿时，请使用者先从剪映导出视频，再按默认 Remotion 路线（路线 B）做。

## 开工前

1. 在仓库根目录运行 `./setup.sh`（自动选 Python 3.10+ 建 `.venv` 并装依赖、两个风格包的字体、预下载转写模型），有 ❌ 先解决。之后命令照常写 `python3 <脚本>`，仓库里的脚本会自动改用 `.venv`，不用激活，也不要自己 `pip install`；脚本报「要 Python 3.10 以上」就是还没跑 `./setup.sh`。自己写 `python3 -c` 或 `python3 -` 要用到依赖时，改写成 `.venv/bin/python`。走剪映路线时运行 `./setup.sh --jianying`。
2. 按顺序读：
   - `skills/live-clip/SKILL.md`：只用第 0–3 步和发布包；第 4 步、轻包装、`jy_title_pack`、`jy_finish`、`mkdoc_trace` 不属于本流程，包装只走本手册第 6 步
   - `skills/live-clip/references/editing-rules.md`：写断句稿前必读
   - `skills/hook-opening/SKILL.md`：开头方法
   - `skills/remotion-cut/SKILL.md`：默认的气口剪辑
   - `skills/behind-word-viz/SKILL.md` 和 `references/user-prefs.md`：包装规则
3. 看 `cases/README.md`，至少读一个和当前素材接近的案例源码。

文档里的 `skills/...` 都相对仓库根目录。文档提到飞书表时，如果使用者没有飞书，就把同样字段写进 `work/<片名>/publish.md`。

## 工作方式

- 默认在每个「确认点」停下，给推荐项，等使用者选。
- 使用者说「全自动」时，直接采用推荐项继续，并把每个决定记到 `work/<片名>/decisions.md`。
- 不覆盖使用者改过的剪映草稿。写入前查修改时间，结果写成新草稿。
- 写剪映草稿前确认剪映已退出。
- 不编造事实。人名、数字、产品名拿不准就列出来问。
- 敏感内容只列风险表，由使用者决定删不删。
- 只开预览，使用者说「导出」才渲染。

## 流程

### 1. 接收素材

| 情况 | 路线 |
|---|---|
| 有剪映草稿 | 公开版不读草稿：请使用者从剪映导出无字幕视频，走上面的默认路线 |
| 只有视频 | 走上面的默认路线（全程 Remotion，按字精剪） |
| 默认路线跑不起来时的备用 | 走 B：按下方「路线 B」转写、定区间、切片，然后从第 6 步继续，跳过 `from_jianying.py` 和 `rebuild_aroll.py` |

下文的「路线 A」指剪映草稿路线，公开版不含。默认路线有按字精剪、气口和响度的全套工具；路线 B 只能按句剪。

先查画面比例、码率、音轨数和 HDR：

```bash
ffprobe -v error -show_entries stream=codec_type,width,height,display_aspect_ratio,bit_rate,color_transfer -of compact <视频>
```

**路线 B：**

```bash
M=~/.cache/hyperframes/whisper/models/ggml-small.bin
ffmpeg -i <视频> -vn -ar 16000 -ac 1 raw.wav
whisper-cli -m $M -l zh -ml 16 --prompt 以下是普通话的句子。 -f raw.wav -osrt -of raw   # 用 raw.srt 做第 2–3 步
ffmpeg -i <视频> -filter_complex "[0:v]trim=start=A:end=B,setpts=PTS-STARTPTS[v0];[0:a]atrim=start=A:end=B,asetpts=PTS-STARTPTS[a0];[0:v]trim=start=C:end=D,setpts=PTS-STARTPTS[v1];[0:a]atrim=start=C:end=D,asetpts=PTS-STARTPTS[a1];[v0][a0][v1][a1]concat=n=2:v=1:a=1[v][a0m];[a0m]loudnorm=I=-13:TP=-1:LRA=11,aresample=48000[a]" -map "[v]" -map "[a]" -c:v libx264 -crf 16 -c:a aac -b:a 320k cut.mp4
ffmpeg -i cut.mp4 -ar 16000 -ac 1 cut.wav
whisper-cli -m $M -l zh -ml 16 --prompt 以下是普通话的句子。 -f cut.wav -osrt -of cut
```

必须人工校对 `cut.srt`：按意群重断为每行 ≤11 字，并按字数比例分配时间，然后导入包装。HDR 素材先转：`skills/behind-word-viz/scripts/to_sdr.sh cut.mp4 sdr.mp4`，再用 `from_srt.py $P sdr.mp4 cut.srt c1`；SDR 素材直接用 `cut.mp4`。

### 2. 判断内容并重构

1. 读逐字稿：默认路线用 `_cut/lines.tsv`，路线 B 用 `raw.srt`。
2. 按分钟做内容地图：观点段、故事段、闲聊、敏感段、录制断档。
3. 按 `skills/live-clip/references/selection.md` 挑能单独成立的选题。
4. 长版结构优先用：**人物钩子 → 先给干货 → 再讲故事**。概念先定义再使用。
5. 逐项检查观众为什么停留、看下去、点赞、评论、关注，并落到具体台词。

**确认点：** 给一张表，列标题方向、时间段、时长、核心观点、重排方式、不用的段落。

### 3. 开头、标题、封面

按 `skills/hook-opening/SKILL.md` 和 `skills/live-clip/references/publish-pack.md`：

- 每条 2–3 版开头，优先选原片里连着说的一句，15 秒内到爆点。
- 每版写清口播第一句、承接句、第一帧、屏幕大字、式子。
- 同时出标题、封面字（人后大字风格 ≤4 字，优先于 publish-pack 的通用上限）、正文、标签、推荐发布时间。

**确认点：** 每条选一版开头。

### 4. 粗剪

写 `cut.json`（开头区间放第一个，`script` 必须等于 `<name>.txt`）：

```json
{"source":"<草稿名或目录>","sent_pause":0.6,"comma_pause":0.35,"word_pause":0.2,"max_gap":0.45,
 "clips":[{"name":"切1_标题","ranges":[[718.35,721.733],[662.2,783.0]],"script":"切1_标题.txt"}]}
```

```bash
python3 skills/jianying-draft/scripts/jy_cut.py cut.json --dry-run   # 只核对首尾字幕，不要正式运行 jy_cut
```

### 5. 精剪和字幕

```bash
JY=skills/jianying-draft/scripts
python3 $JY/jy_tighten.py cut.json --dump 切1     # 生成 切1_标题.txt，按 editing-rules 修改
python3 $JY/jy_tighten.py cut.json --dry-run      # 通读字幕
python3 $JY/jy_tighten.py cut.json                # 写入新草稿
python3 $JY/jy_check.py <草稿目录>                 # 回听查漏音和切字
python3 $JY/jy_peaks.py <草稿> --thresh 8         # 查切在波峰的刀口
python3 $JY/jy_merge.py <源>_切片合集 <草稿…> --names <名…>
```

标准：

- 演讲、直播气口：句号 0.6、逗号 0.35、句内 0.2；开头 5 秒稍紧但不跳。
- 保留句首连接词，小结巴藏字幕不删音。
- 人声 -13 LUFS。
- 同音字、人名、数字对着上下文校对，拿不准的列进「待确认的词」。
- 字幕按意群断行，每行 ≤11 字，不拆词，行首不放「的了着地」。

**确认点：** 交付逻辑和完播诊断、待确认词、发布风险表，等使用者在剪映改一版。

### 选包装风格

使用者没指定时，按内容选一种并说明理由：

| 内容 | 风格 | 走哪步 |
|---|---|---|
| 观点、金句、人生选择、演讲切片，人在画面下半 | **人后大字** `behind-word-viz` | 第 6 步 |
| 讲人物、公司、产品之间的关系，科技八卦，要放很多图 | **圆窗关系图** `pip-board-viz` | 第 6B 步 |
| 线下演讲但需要补图 | 圆窗关系图的「演讲场景叠加」，人保持全屏 | 第 6B 步 |

### 6. 人后大字包装

严格按 `skills/behind-word-viz/SKILL.md` 的流程：

```bash
SK=skills/behind-word-viz
P=projects/<片名>-behind
$SK/scripts/new_project.sh $P
python3 $SK/scripts/from_jianying.py $P <草稿目录> <时间线名，单条草稿写 -> c1   # 路线 A
python3 $SK/scripts/rebuild_aroll.py $P c1                                     # 路线 A
# 路线 B 改用：python3 $SK/scripts/from_srt.py $P <sdr.mp4 或 cut.mp4> cut.srt c1
# 路线 A 的原片若是 HDR：rebuild_aroll 后用 to_sdr.sh 转口播，再抠像
python3 $SK/scripts/chk_aroll.py $P c1
$SK/scripts/person.sh $P c1
# 重写 $P/_work/en/c1.txt：每行「中文字幕 | English」，行数和中文都要与当前字幕一致；中文改过就重翻
python3 $SK/scripts/make_data.py $P
# 重写 $P/_work/behind_spec.json、$P/src/C1.tsx；在 $P/src/Root.tsx 把 C1-示例 改成 C1-片名
python3 $SK/scripts/behind_place.py $P
$SK/scripts/subset_font.sh $P
npx --prefix $P tsc --noEmit -p $P
```

`from_jianying.py` 要求主轨不变速；导入前不要运行 `jy_finish`。如果草稿已有变速或复合片段，请使用者导出无字幕 mp4，改走 `from_srt.py`。

每条 3–7 个人后大字，只给判断词和金句。上半区一个贯穿母题，真图优先，少字。

### 6B. 圆窗关系图包装

这条路线全程 Remotion，不写剪映草稿，字体和音效用 `skills/pip-board-viz/assets/`。先读 `skills/pip-board-viz/SKILL.md` 和 `references/user-prefs.md`，再看 `cases/pip-board/` 里接近的案例。

```bash
SK=skills/pip-board-viz; RC=skills/remotion-cut/scripts; P=projects/<片名>-pip
$SK/scripts/new_project.sh $P --cut-first --title "第一行|第二行|english"   # 自动声明 pip-board
python3 $RC/rc_ingest.py <视频> $P
# plan、cut、preview 同默认路线第 3–5 步；确认气口后：
python3 tools/gate.py receipt $P package --case <cases/pip-board 下的目录名>   # 写回执
python3 $RC/rc_finalize.py $P c1 --target pip
$SK/scripts/new_project.sh $P --adopt                # 校验输入、同步片长、人脸跟踪、字体子集

# 写 $P/_gate/storyboard.md、$P/src/scenes/*.tsx、$P/src/ARoll.tsx、$P/src/Sfx.tsx，在 $P/src/Main.tsx 挂上场景并删掉 Example
(cd $P && ./scripts_subset.sh)
python3 $SK/scripts/font_check.py $P
npx --prefix $P tsc --noEmit -p $P
(cd $P && node qa.mjs range 0 <片长秒> 2)            # 看 $P/_work/qa/sheet_*.jpg
python3 tools/gate.py round $P begin                 # 至少两轮，最后一轮加 --final；每轮改 src 后重跑 qa.mjs
# 写 $P/_gate/review.md（每张：### sheet_00.jpg / 检查：… / 修复：…）
python3 tools/gate.py $P package
```

已有成品口播时，第一步改成 `new_project.sh $P --input <目录>`，目录里放 `public/aroll.mp4`（1080×1920、30fps）、`_work/tokens.txt`（每行 `词|成片秒`）、`_work/subtitles.json`（`[{"start":0.0,"end":0.81,"zh":"中文","en":""}]`），但闸门 package 仍要求前面三阶段通过。

`package` 查：输入契约、口播响度和真峰值 ≤ -1 dBTP、分镜形态和 `AROLL_TRACK` 一致、圆窗段有真实关系图或大图（演讲版全程 FULL 用叠加部件）、不抄模板和案例、字体、tsc、QA 全片覆盖、审片轮次和案例并排、按圆窗案例标定的节奏（包装占比、过满；静止段按规则 11 写理由）。英文字幕写在 `_work/subtitles.json` 的 `en`，要么每条都写要么都不写；重跑 `rc_finalize.py` 时中文变了的行英文会被清空，要重翻。

使用者说导出后：写 `_gate/user_confirmed_export.txt`，`(cd $P && ./render_chunks.sh)`，再 `python3 tools/gate.py $P export --mp4 $P/out/成片.mp4`，最后贴 `gate.py report $P`。成片已含字幕、黑透、开头标题、人声和音效。

### 7. 自查

```bash
SK=skills/behind-word-viz; P=projects/<片名>-behind
$SK/scripts/review.sh $P "C1-片名:c1"   # 必须与 Root.tsx 的 id 一致；出现「0 帧」即失败
ls $P/out/seq/sheet_c1_*.jpg
python3 $SK/scripts/matte_qa.py $P c1
```

逐张看联系表：字是否截断、碰撞、被黑透压住、大字停留太短、上方太满；再把字幕从头到尾读一遍，中文有没有同音错字，英文是不是对着当前中文。修完再开 Studio 交付预览。

### 8. 导出和封面

使用者说导出后：

1. HDR 必须在第 6 步抠像前转：`$SK/scripts/to_sdr.sh 原.mp4 sdr.mp4`。导出前换高清画面并保留已对齐的声音：
   ```bash
   ffmpeg -i <高清无字幕版> -i $P/public/aroll_c1.mp4 -map 0:v:0 -map 1:a:0 -vf "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30" -c:v libx264 -crf 14 -c:a copy -shortest $P/public/aroll_c1_hd.mp4
   mv $P/public/aroll_c1_hd.mp4 $P/public/aroll_c1.mp4
   ```
2. `python3 $SK/scripts/sync_duration.py $P c1`，再 `python3 $SK/scripts/person_windows.py $P c1`，并给 `src/C1.tsx` 的 `<Clip>` 加 `matte="windows"`。
3. `$SK/scripts/export.sh $P <绝对输出目录> "C1-片名:文件名"`（导出 BT.709，并自动测量和修正音画偏移，报 FAIL 时不要交付）。
4. 整条解码复核，核对响度和音画同步。
5. 封面：`mkdir -p $P/_work/cover && cp $SK/scripts/cover/layered.py $P/_work/cover/`；从原片按原分辨率取帧，用 `swift $SK/scripts/cover/seg_still.swift 帧.png 遮罩.png` 抠像；修改副本 `__main__` 里的文件名、封面字、英文、裁切框和坐标，只输出 3:4、4:3，并和成片放同一文件夹。
6. 列出原片、口播素材、成片的分辨率和码率。

## 交付清单

- 剪映草稿或成片路径
- 开头、标题、封面字、正文、标签、发布时间
- 原时长 → 成片时长
- 待确认的词
- 发布风险表
- 没验证的部分
