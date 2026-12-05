---
name: remotion-cut
description: 不走剪映的口播粗剪和气口精剪：从一条视频转写逐字时间，按断句稿生成帧精确 EDL、字幕和最终音频，在 Remotion Studio 里预览；使用者确认后生成原生分辨率口播，交给人后大字或圆窗关系图继续包装。当用户说「不走剪映」「全用 Remotion」「气口剪完先预览」「确认后直接包装」时使用。本 skill 不带字体和音效，字体音效由所选风格包自己提供。
---

> 作者：**喂鱼**（sakuraoxo）· [weiyu-vibevideo-skills](https://github.com/sakuraoxo-clio/weiyu-vibevideo-skills) · CC BY-NC-SA 4.0：个人免费使用，禁止商用，转载或改编请保留署名。

# Remotion 气口剪辑

## 流程

`$P` 是所选风格包 `new_project.sh` 建好的 Remotion 工程；圆窗关系图要用 `--cut-first` 建。

```bash
RC=skills/remotion-cut/scripts
python3 $RC/rc_ingest.py <视频> $P [--start 秒 --end 秒]
# 改 $P/_cut/script.txt
python3 $RC/rc_cut.py $P
# 通读 $P/_cut/subs.json 全文，写 $P/_gate/proofread.md（见「同音字校对」）
python3 $RC/rc_qa.py $P
(cd $P && npx remotion studio src/index.ts --port 3200)
```

打开 `A-气口预览` 检查。**这里停下等使用者确认，不渲染视频。** 要改就改 `script.txt`，重跑 `rc_cut.py`，刷新 Studio。Props 里的 `showMarkers` 可以关掉源时间和刀口标记。

确认后：

```bash
python3 $RC/rc_finalize.py $P c1                 # 人后大字
python3 $RC/rc_finalize.py $P c1 --target pip    # 圆窗关系图，之后运行 skills/pip-board-viz/scripts/new_project.sh $P --adopt
```

## 断句稿

一行一条字幕，分词用 `|` 隔开，词序不能变。

| 写法 | 作用 |
|---|---|
| `[字]` | 删音频和字幕 |
| `字{改字}` | 音频不变，只改字幕 |
| `字{}` | 音频不变，藏字幕 |
| 行首 `~` | 整行删除 |
| `，、` | 半句停顿 |
| `。？！` | 整句停顿 |

默认气口：句号 0.6 秒，逗号 0.35 秒，句内 0.2 秒，超过 0.45 秒的句内空隙才压。成片前 5 秒用 0.4、0.25、0.15，稍紧但不删字。句首连接词默认保留，小结巴优先用 `字{}` 藏字幕。

字幕每行不超过 11 个字宽，不拆词，行首不放「的了着地得」。`rc_cut.py` 会提示超长行和行首虚词。

## 术语表

`skills/remotion-cut/glossary.tsv` 记转写常听错的词，使用者可以直接加行、删行。每行用 Tab 分三列：错词、正词、英文字幕里必须出现的译法（可不写）。自带一条：`作品级 → 作品集 → portfolio`。

- `rc_ingest.py` 生成断句稿时把错词写成 `字{改字}`（`作|品|级{集}`），`lines.tsv` 也显示正词。**只改字幕显示，分词、音频和时间都不动。**
- `rc_qa.py` 复听时按同一张表比对。
- 字幕里还留着错词，或英文没用指定译法，闸门不放行。确认这条素材里说的就是左边那个词时，请使用者从表里删掉这一行。
- 使用者指出新的听错词时，先用 `字{改字}` 改这条片，再把它加进术语表。

## 同音字校对

`rc_cut.py` 之后、`rc_qa.py` 之前做，闸门 cut 阶段检查 `_gate/proofread.md`：

1. 把 `_cut/subs.json` 的字幕从头到尾读一遍，对着上下文找同音字、近音词、人名、数字（例：求职语境里的「作品级」应是「作品集」）。
2. 可疑的词回到 `_cut/lines.tsv` 看时间，用 `字{改字}` 改，重跑 `rc_cut.py`。
3. 写 `_gate/proofread.md`：

```markdown
通读：共 38 条字幕，首行「所以这就是为什么」，末行「我就不留了」

## 疑点
| 时间 | 听到 | 定稿 | 理由 |
|---|---|---|---|
| 12.34 | 作品级 | 作品集 | 上下文在讲求职要带的材料，术语表也有这条 |
```

- 时间是逐字稿（母版）秒数，「听到」要能在逐字稿这个时间前后 2 秒找到，「定稿」要在当前字幕里（删掉的写 `删除`，藏掉的写 `藏字幕`）。怀疑过但回听确认没错的词也可以登记，定稿和听到写一样。
- 每个 `字{改字}` 都要有一行，术语表自动改的也算。
- 一个疑点都没有时不放表格，写 `无疑点：<怎么查的>`。
- 字幕每次重新生成（重跑 `rc_cut.py`）这份记录就过期，要重读重写。
- 中文改过，英文必须对着新中文重翻：人后大字的 `_work/en/<id>.txt` 每行写 `中文字幕 | English`，圆窗写在 `_work/subtitles.json` 的 `en`。

## 产物

| 文件 | 内容 |
|---|---|
| `_cut/edl.json` | `segs[]`：`at` 成片起始帧，`from`、`to` 母版帧区间（to 不含） |
| `_cut/subs.json` | `[[起秒, 止秒, "中文"], ...]`，成片时间 |
| `_cut/words_out.json` | `[["词", 成片秒], ...]` |
| `public/cut_audio.wav` | 预览和成片共用的音频，已做 1 帧淡入淡出、声道填充、-13 LUFS，WAV 和 AAC 解码后的真峰值都 ≤ -1 dBTP |

## 交给风格包

**人后大字：** `public/aroll_<id>.mp4`、`_work/<id>_subs.json`、`_work/<id>_segs.json`。

**圆窗关系图：**

- `public/aroll.mp4`：1080×1920，30fps，人声已定响度
- `_work/tokens.txt`：UTF-8，每行 `词|成片秒`
- `_work/subtitles.json`：`[{"start": 0.0, "end": 0.81, "zh": "中文", "en": ""}]`，时间为成片秒，按时间排序，互不重叠
- `config.ts` 的 `DURATION_FRAMES` 由 `new_project.sh $P --adopt` 同步

不走剪映时，圆窗关系图的字幕、黑透和开头标题都要在它自己的 Remotion 模板里实现。

## 注意

- 文字复查只能发现明显漏字和多字，刀口要有人戴耳机听一遍。
- 同音字、人名、数字按上面「同音字校对」处理；闸门只能核对登记，查不出没登记的错字。
- HDR 素材在 `rc_ingest` 里转成 BT.709 SDR，之后都用这份母版。
