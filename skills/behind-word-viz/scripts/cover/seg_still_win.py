#!/usr/bin/env python3
"""Windows/跨平台单帧封面人像分割（替代 macOS cover/seg_still.swift）：
使用 RobustVideoMatting (RVM) ONNX 对单张图片迭代推理收敛，输出同尺寸 8-bit 灰度遮罩 PNG。

用法: seg_still_win.py <in.png> <out_mask.png>
"""
import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../../tools"))  # noqa: E401,E702
try: import kit_python  # noqa: E701,F401  没进 .venv 时自动转过去，见 tools/kit_python.py
except ImportError: pass  # noqa: E701
from pathlib import Path
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[4]
MODEL_PATH = ROOT / "_models/rvm_mobilenetv3_fp32.onnx"


def main():
    if len(sys.argv) != 3:
        raise SystemExit("用法: seg_still_win.py <in.png> <out_mask.png>")
    if not MODEL_PATH.is_file():
        raise SystemExit(f"缺 RVM 模型 {MODEL_PATH}，请先运行 python setup.py")

    import onnxruntime as ort
    avail = ort.get_available_providers()
    providers = [p for p in ("CUDAExecutionProvider", "CPUExecutionProvider") if p in avail]
    try:
        sess = ort.InferenceSession(str(MODEL_PATH), providers=providers or ["CPUExecutionProvider"])
    except Exception:
        sess = ort.InferenceSession(str(MODEL_PATH), providers=["CPUExecutionProvider"])

    im = Image.open(sys.argv[1]).convert("RGB")
    W, H = im.size
    arr = np.asarray(im, dtype=np.float32) / 255.0
    src = np.transpose(arr, (2, 0, 1))[None, ...]
    ratio = np.array([min(1.0, 512.0 / max(W, H))], dtype=np.float32)
    rec = [np.zeros((1, 1, 1, 1), dtype=np.float32) for _ in range(4)]
    pha = None
    # RVM 对单帧连续喂入 4 次让循环状态收敛，边缘更干净
    for _ in range(4):
        _, pha, *rec = sess.run(
            None,
            {
                "src": src,
                "r1i": rec[0],
                "r2i": rec[1],
                "r3i": rec[2],
                "r4i": rec[3],
                "downsample_ratio": ratio,
            },
        )
    mask = np.clip(pha[0, 0] * 255.0, 0, 255).astype(np.uint8)
    out_path = Path(sys.argv[2])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(mask, mode="L").save(out_path)


if __name__ == "__main__":
    main()
