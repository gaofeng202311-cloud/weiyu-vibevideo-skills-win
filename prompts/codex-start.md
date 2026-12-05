# Codex 启动提示词

你要做的是复现这个仓库里已定稿的剪辑水准，不是做一条“差不多”的视频。**读完源码并写出读码笔记之前，不许转写、剪辑或写包装代码。**

## 1. 确认位置

在仓库根目录运行：

```bash
pwd
git rev-parse --show-toplevel
ls AGENTS.md skills cases
```

不在仓库根目录就先切过去。然后完整读 `AGENTS.md`。

## 2. 选风格和案例

- 观点、演讲、直播切片：默认用 `skills/behind-word-viz`。
- 讲人物或公司关系：用 `skills/pip-board-viz`，按 `AGENTS.md` 第 6B 节建工程（`new_project.sh <工程> --cut-first`）。
- 使用者点名风格时，听使用者的。

看 `cases/README.md`，选 **2 个**最接近当前视频的案例：一个内容接近，一个节奏或时长接近。人后大字的案例在 `cases/0*`，圆窗的案例在 `cases/pip-board/0*`，只选所选风格的。

## 3. 必须完整读的文件

用能输出全文的方式分段读到文件末尾。**不许只用 `grep`、`head`、`tail`、摘要或文件名来判断内容。** 文件太长就按行分段继续读。

通用规则：

- `skills/live-clip/references/selection.md`
- `skills/live-clip/references/editing-rules.md`
- `skills/live-clip/references/publish-pack.md`
- `skills/live-clip/references/risk-check.md`
- `skills/hook-opening/SKILL.md`
- `skills/hook-opening/references/hook-patterns.md`
- `skills/hook-opening/references/opening-package.md`
- `skills/remotion-cut/SKILL.md`

所选风格包：

- `SKILL.md`
- `references/` 下的全部 `.md`
- 模板（`assets/template/`）里的 `src/Root.tsx`、`src/kit*.tsx`，以及圆窗风格的 `src/pipkit.tsx`、`src/speechkit.tsx`、`src/ARoll.tsx`、`src/Sfx.tsx`、`qa.mjs`

两个案例：

- 分镜源码：`src/C*.tsx` 或 `src/scenes/*.tsx`
- 组件：`src/kit*.tsx`、`src/pipkit.tsx`、`src/speechkit.tsx`（存在时）
- 时间数据：`src/behind.ts`（存在时）
- 字幕（人后大字 `src/data.ts`，圆窗 `_work/subtitles.json`）至少读开头 30 条、中段 30 条、结尾 30 条，并和分镜时间对照

## 4. 写读码笔记

写到 `work/<片名>/source-notes.md`，每一项都要带 `文件:行号`：

1. **读过的文件清单**：路径和总行数。
2. **两个案例的分镜拆解**：逐段写时间、口播、画面、动效、音效，以及画面比耳朵多给了什么。
3. **贯穿母题**：这条片用什么画面串起来，第一次出现和回收分别在哪里。
4. **人后大字或关系图**：每个词为什么选它，出现多久，和台词怎么卡点。
5. **节奏数据**：视觉事件间隔、最长静止时间、全屏和包装段的比例。
6. **组件用法**：实际用过的组件、关键参数和入场方式。
7. **这套风格明确不做的事**：至少 8 条，必须来自规则文件。
8. **本片怎么用**：准备借鉴什么，不能照抄什么，本片自己的母题是什么。

写不出行号，就说明还没读到，回去读。不许编造行号。

## 5. 开工规则

- 严格按 `AGENTS.md` 的默认路线逐步做，圆窗风格换成第 6B 节的命令。每步都运行 `python3 tools/gate.py <工程> <阶段>` 并贴真实输出，最后贴 `python3 tools/gate.py report <工程>`。
- 写每个镜头前，先回看笔记里对应的案例写法。
- 不许复制案例文案，不许用模板示例充数，不许用占位内容冒充完成。
- 气口剪完把字幕从头到尾读一遍查同音字，写 `_gate/proofread.md`；中文改过，英文必须重翻。
- 至少自查两轮：抽帧看图，列出带时间点的问题，改代码，再抽帧复查。最后和所选案例并排比较版式、字号、密度、动效和字幕安全区。
- 看不了图片时要明确告诉使用者，不能声称已经看过画面。
- 遇到报错先查原因，不许绕过检查、降低标准或修改验收阈值。
- Python 用 `./setup.sh` 建的 `.venv`：命令照常写 `python3 <脚本>`，脚本会自动转过去；报「要 Python 3.10 以上」或缺依赖时重新运行 `./setup.sh`，不要自己 `pip install`，不要改用别的解释器。
- 到确认点必须停下等使用者，除非使用者明确说“全自动”。
- 使用者没说“导出”就不渲染成片，只开 Studio 预览。
- 在沙箱里（`echo $CODEX_SANDBOX` 有值）Chromium 和 Vision 起不来：预览、渲染、联系表、抠像、导出、闸门的 `package` 和 `round begin` 都按 `AGENTS.md`「沙箱里渲染」用 `python3 tools/render_request.py`。开工时先跑 `python3 tools/render_request.py status`；助手没在运行就停下，把它打印的那条 `cd … && python3 tools/render_helper.py` 原样发给使用者，等使用者在普通终端里启动后再继续。

## 6. 第一条回复

读完并写好笔记后，只回复：

1. 选了哪个风格和哪两个案例，为什么。
2. `source-notes.md` 的路径。
3. 从案例里学到的 5 条具体做法，每条带 `文件:行号`。
4. 这条视频的处理计划，以及下一步需要使用者确认什么。
