---
name: pip-board-viz
description: 竖屏口播/对谈的「圆窗关系图」包装风格包，全程 Remotion：B-roll 时人缩进右上角金边圆窗，背后是同一画面虚化压暗；中间放居中大图，用人物或公司关系图讲谁跟谁的关系，讲到谁镜头推到谁、其余失焦、关系线逐条画出、最后拉全景；还有新闻标题墙、自循环环形图、复古终端、数字滚动和收入条。全屏说话段靠跳切推近、缓推停住和猴尊宋体重点字撑节奏。字幕、上下黑透和开头标题都在 Remotion 里渲染，字体和音效随包自带。适合讲人物、公司、产品关系的科技口播和对谈。
---

> 作者：**喂鱼**（sakuraoxo）· [weiyu-vibevideo-skills](https://github.com/sakuraoxo-clio/weiyu-vibevideo-skills) · CC BY-NC-SA 4.0：个人免费使用，禁止商用，转载或改编请保留署名。

> **动手前先读 `references/user-prefs.md`**，并按里面的规则做。

# 圆窗关系图 · 竖屏包装风格包

可运行案例见仓库 `cases/pip-board/`。基础组件见 `references/components.md`，本包部件在模板的 `src/pipkit.tsx` 和 `src/speechkit.tsx`。

## 风格一屏看懂

| 元素 | 规矩 |
|---|---|
| 画布 | 竖屏 1080×1920，30fps。字幕在 y≈1445–1600，B-roll 内容放 y 600–1360 |
| A-roll | 三种形态：`FULL` 全屏；`PIP` 右上金边圆窗 [712,330,300,300]（内缩放 0.68，留肩膀），背后铺同一画面 blur 34 + 压暗到 0.26；`BACK` 全屏虚化（全景总结用）。圆窗画在 B-roll **上面** |
| 圆窗对脸 | `face_track.py` 用 macOS Vision 按 10fps 找脸，锁定最大且离上一帧最近的主讲人，中值 + 0.6s 居中平均，写 `src/faceTrack.json`；圆窗按它取景，脸高按中位数归一（0.85–1.2）。全屏不跟踪，保留手持感 |
| 全屏运镜 | `ARoll.tsx` 的 `ZOOM` 表：开头 1.21 → 0.4s 缓到 1.00 → 慢推 1.10；金句跳切推近 1.12（两个 key 差 1 帧）；情绪句 0.5s 缓推到 1.10 停住；PIP 回 FULL 时先归 1.0 |
| 图 | **居中**，圆窗压到一点没关系。照片直角 9–10px 白边 + 投影；图标保留 App 圆角；名字 PingFang + 英文 Cherolina 黄色**小写**。入场 1.06 推到 1.0 后停住，不蠕动 |
| 关系图 | 世界坐标排节点，`<Cam keys>` + `look(qx,qy,s)` 推拉摇；`makeFocus` 对焦表：讲到谁谁清楚，其余 blur 9 + 压暗；关系线 `Edge` 实色灰 #8E8E8E，箭头按像素 18px，线从名字/英文**下面**开始画；收尾拉全景，已有关系线按讲述顺序逐条点亮（`Edge lit`），淡出前停 ≥1 秒 |
| 全屏重点字 | `KeyLine`：猴尊宋体 170 号，y≈1150（下巴下、字幕上），局部压暗带托字，英文 Cherolina 96 号小写压右下。一分钟 3–4 个，只给判断词和金句 |
| 胶囊 | `Chip`：一屏最多一个 accent（黄底）；放在图的名字/英文**下面至少 80px**（y≈1330），别和名字叠 |
| 中文标点 | 画面里一律全角（「中国：」「太老了，」） |
| 字幕 | 思源黑体约 60px，白字，右下黑阴影，30% 黑底框，上沿 y=1445；英文 32px，无标点 |
| 黑透 | 顶部 300px 0.75→0，底部 560px 0.8→0，全程 |
| 开头标题 | 两行猴尊宋体，最大 150px，第二行白到淡黄渐变，Cherolina 小写英文，top 250，默认 7.5 秒 |

规矩的完整清单见 `references/style-rules.md`，母题见 `references/motifs.md`。

## 流程

`$SK` = `skills/pip-board-viz`，`$P` = 新工程（建议 `projects/<片名>-pip`）。命令都在仓库根目录运行。本包不依赖剪映。

走 `skills/remotion-cut` 时先 `$SK/scripts/new_project.sh $P --cut-first --title "…"`，气口确认并 `rc_finalize.py $P c1 --target pip` 后运行 `$SK/scripts/new_project.sh $P --adopt`，然后从第 3 步继续；闸门命令见仓库 `AGENTS.md` 第 6B 节。

1. **准备输入**（已有成品口播时），放在同一个目录：
   - `public/aroll.mp4`：1080×1920、30fps，人声已定响度。HDR 素材要先转 SDR。
   - `_work/tokens.txt`：UTF-8，每行 `词|成片秒`，是卡点依据。
   - `_work/subtitles.json`：`[{"start": 0.0, "end": 0.81, "zh": "中文", "en": ""}]`，时间为成片秒，按时间排序，互不重叠。
2. **建工程**：`$SK/scripts/new_project.sh $P --input <输入目录> --title "第一行|第二行|english"`。脚本会校验输入，复制本包的字体和音效，做人脸跟踪和字体子集，并建独立 git 仓库。
3. **人脸**：看 `face_track.py` 输出的缺帧率，超过 15% 就抽帧看是不是锁错人。全屏取景点是 `config.ts` 的 `FACE_X/FACE_Y`，用 `$SK/scripts/face_grid_v.sh $P/public/aroll.mp4 $P/_work/face.jpg` 读，或取 faceTrack 的中位数。换 A-roll 后必须重跑 face_track。
4. **节奏总表**（`_gate/storyboard.md`，`## 分镜` 下一张表：时间、口播、形态、画面、母题、画面比耳朵多给了什么）。每 3–6 秒一个视觉事件；人脸（FULL + PIP）≥ 2/3；单段圆窗 B-roll ≤ 约 17 秒，中间用全屏说话段喘气；全屏段靠推拉 + 1 个重点字。
5. **找图**：优先使用者提供的素材，其次 App Store 图标（`itunes.apple.com/search`）、GitHub 组织头像、维基共享资源（记录许可证，原图太小就放弃）。存 `public/img/`，水印和拼图先裁。
6. **写镜头**：`src/scenes/ChN.tsx` 按章拆，`Main.tsx` 挂上；`ARoll.tsx` 写 `AROLL_TRACK` + `ZOOM`；`Sfx.tsx` 写 `CUES`。字幕在 `_work/subtitles.json`，标题在 `src/title.json`。改完文字跑 `./scripts_subset.sh`，开 Studio 和交付前跑 `python3 $SK/scripts/font_check.py $P`。
7. **抽帧自查**：在工程里 `node qa.mjs range 0 <片长秒> 2`（过闸门要全片覆盖、间隔 ≤2 秒），看 `_work/qa/sheet_*.jpg`。专看：图有没有居中、连线和胶囊有没有压到名字和英文、标题和字幕有没有被挡、半角标点、编造的数字（口播说「几千万」就别滚到 3000）、圆窗段太空（图标 < 250px 就显小）。
8. **只给预览，不渲染**：`npx remotion studio --no-open --port 3137` + 分段时间表。小样、片段、音频测试都不渲，使用者说「渲染/导出」才渲。
9. **导出**（使用者说导出后）：在工程里 `./render_chunks.sh`，输出 `out/成片.mp4`，含画面、字幕、标题、黑透、人声和音效。
   - 渲染前清 `$TMPDIR/remotion-webpack-bundle-*`，并关掉本工程 Studio。只按端口杀：`kill $(lsof -ti tcp:3137)`，别用宽匹配杀进程。
   - 帧数核对 = `DURATION_FRAMES` = `aroll.mp4` 帧数；导出后整条解码复核，并核对响度和音画同步。

## 场景变体

- **开头标题还在时要进圆窗**：标题在 y≈250–650，默认圆窗会压第二行，改成 `PIP: rect [712,520,300,300]`，或等 7.5 秒后再切圆窗。
- **横屏原片**：在输入阶段裁成 1080×1920 的 `aroll.mp4`，本包不再改构图。
- **直播近景**（脸在中间、下巴 y≈1330）：全屏段 KeyLine 用 `top≈1250 size 120–150`、胶囊 cy≈1395；放图时切 PIP，圆窗内缩放 z≈0.35，图和清单放 y 900–1400，别顶到圆窗（圆窗底 820）。
- 开头标题就是那句口播时，画面别再做同一句重点字，只推镜。
- **人在画面下半**（帽檐顶 y≈420）且标题不常驻：素材、动效和重点字都放头顶 y≈150–420。KeyLine 用 `top={185} shade="top"`。

### 演讲场景叠加

人在台上讲、现场有观众时**不缩圆窗**：A-roll 全程 `FULL`，补充素材叠在胸口以下、字幕以上（y≈900–1400）。部件在 `src/speechkit.tsx`：

- `LowShade`：从画面底部往上的整条黑色渐变托字，不要只压一块。
- `Bubbles`、`Chips`、`Chain`、`Checklist`、`Icons`、`Steps`、`Big`。
- `FullImage`：可以整屏 B-roll（cover 铺满，`cam` 推到要讲的位置，`spot` 压暗其余）；没给 cam 就 1→1.08 缓出放大。
- `Grow`：卡片出现后缓慢放大。图要大，挡住人也行。
- 不要：抽象比喻图、卡片黄色描边、一行小字说明、和背景融成一片的进度条、画的书堆、多余胶囊。
- Studio 里误拖会把 `translate` / `scale` 写进源码，渲染前 `git diff` 看一眼。

### 报告和文档原文证据

- 整页铺满画面（纸白底），镜头对到那段话或那张图，荧光笔逐行刷黄，别做悬浮小纸条。
- 文字段默认 1.5 倍（行宽约 1035px 刚好不裁行头尾）；英文段落别再推近。图表按宽度铺满后再推到要讲的那块。
- 所有运镜一律 inOut 缓动、到点停住；多段路径用一条连续曲线 + 一次缓动。
- 纸面上的胶囊用 `Chip dark` 或 accent；数字滚动和白字标签要等整页退场后再出。

## 硬规矩

- **出现中国全国地图（地形图、行政图、定位图都算）必须加一行说明字，写明包含中国台湾**，比如「地形示意图 · 中国领土包含中国台湾」，放图正下方，和图同进同出。
- **改完文案必须重跑字体子集**：猴尊宋体 woff2 按文案子集化，新字不在子集里会退回系统字体。写完镜头先跑 `./scripts_subset.sh`，再查 QA 帧。
- **声画互补**：画面补口播没给的信息，不复述。口播列举方法或东西时，每样真的演一遍；胶囊只给结构词和判断词。写分镜时每段自问「画面比耳朵多给了什么」。
