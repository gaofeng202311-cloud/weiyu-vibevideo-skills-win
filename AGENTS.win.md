# Windows GPU 运行手册（weiyu-vibevideo-skills-win）

本仓库已在 `win-adapt` 分支完成 Windows 原生适配（Python 3.10+ / Node 18+ / FFmpeg / RTX 3080 CUDA）。
在 Windows 上请遵循以下规范，**不要**运行 `.sh` / `swift` / `render_helper.py` / `python3`（Windows 的 `python3` 常指向微软商店空壳）。

## 1. Python 入口与环境初始化

- 初始化环境（首次执行一次）：`python setup.py`（默认自动启用 CUDA GPU，加 `--cpu` 可强制纯 CPU）。
- 后续所有脚本统一使用仓库虚拟环境运行：
  `.\.venv\Scripts\python.exe <脚本>`（在仓库根目录执行，或使用绝对路径 `<仓库路径>\.venv\Scripts\python.exe`）。
- 本机可直接运行 Chromium、Remotion Studio、FFmpeg 与 ONNX/CUDA，**不需要**使用 `tools/render_helper.py` 或 `tools/render_request.py`。

## 2. macOS → Windows 命令对照表

| 原始手册命令 (macOS / zsh / swift) | Windows 改用命令 (`.venv\Scripts\python.exe`) |
|---|---|
| `./setup.sh` | `python setup.py` |
| `python3 tools/gate.py ...` | `.\.venv\Scripts\python.exe tools/gate.py ...` |
| `skills/behind-word-viz/scripts/new_project.sh $P` | `.\.venv\Scripts\python.exe skills/behind-word-viz/scripts/new_project.py $P` |
| `skills/behind-word-viz/scripts/person.sh $P c1` | `.\.venv\Scripts\python.exe skills/behind-word-viz/scripts/person.py $P c1` |
| `swift .../seg.swift in.mp4 W H` | `.\.venv\Scripts\python.exe skills/behind-word-viz/scripts/seg_win.py in.mp4 W H`（RVM ONNX + CUDA） |
| `swift .../cover/seg_still.swift in.png mask.png` | `.\.venv\Scripts\python.exe skills/behind-word-viz/scripts/cover/seg_still_win.py in.png mask.png` |
| `skills/behind-word-viz/scripts/subset_font.sh $P` | `.\.venv\Scripts\python.exe skills/behind-word-viz/scripts/subset_font.py $P` |
| `skills/behind-word-viz/scripts/review.sh $P "C1-片名:c1"` | `.\.venv\Scripts\python.exe skills/behind-word-viz/scripts/review.py $P "C1-片名:c1"` |
| `skills/behind-word-viz/scripts/export.sh $P <输出目录> "C1-片名:文件名"` | `.\.venv\Scripts\python.exe skills/behind-word-viz/scripts/export.py $P <输出目录> "C1-片名:文件名"` |
| `skills/behind-word-viz/scripts/to_sdr.sh in.mp4 out.mp4` | `.\.venv\Scripts\python.exe skills/behind-word-viz/scripts/to_sdr.py in.mp4 out.mp4` |
| `skills/pip-board-viz/scripts/new_project.sh $P ...` | `.\.venv\Scripts\python.exe skills/pip-board-viz/scripts/new_project.py $P ...` |
| `skills/pip-board-viz/scripts/prep_sfx.sh $P` | `.\.venv\Scripts\python.exe skills/pip-board-viz/scripts/prep_sfx.py $P` |
| `(cd $P && ./scripts_subset.sh)` | `.\.venv\Scripts\python.exe $P/scripts_subset.py` |
| `(cd $P && ./render_chunks.sh)` | `.\.venv\Scripts\python.exe $P/render_chunks.py` |
| `skills/pip-board-viz/scripts/face_track.py` | 原命令不变（Windows 自动切换 OpenCV YuNet，输出同格式 `faceTrack.json`） |
| `skills/behind-word-viz/scripts/person_windows.py` | 原命令不变（Windows 自动调用 `seg_win.py`） |
| `skills/remotion-cut/scripts/rc_*.py` | 改用 `.\.venv\Scripts\python.exe skills/remotion-cut/scripts/rc_*.py ...` |

## 3. 注意事项

- **协议限制**：本仓库为 **CC BY-NC-SA 4.0（个人免费使用，禁止商用，保留署名「喂鱼（sakuraoxo）」和原仓库链接）**。
- **路径与编码**：工作区与工程目录统一保持英文路径避免 C++ / Webpack 路径兼容问题；中文脚本已通过 `tools/kit_python.py` 自动启用 UTF-8。
- **阶段闸门**：依然严格遵守 `AGENTS.md` 中的 `tools/gate.py` 顺序过关、视觉审片、确认点留痕与最终 `gate.py report` 规则。
