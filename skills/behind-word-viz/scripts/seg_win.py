#!/usr/bin/env python3
"""Windows/跨平台视频人像分割（替代 macOS seg.swift）：
使用 RobustVideoMatting (RVM) ONNX + CUDA GPU（自动回退 CPU），
将每帧 8-bit 灰度遮罩 (W*H 字节) 写入 stdout，供 ffmpeg alphamerge 编码。

用法: seg_win.py <in.mp4> <W> <H> > out.gray
"""
import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../tools"))  # noqa: E401,E702
try: import kit_python  # noqa: E701,F401  没进 .venv 时自动转过去，见 tools/kit_python.py
except ImportError: pass  # noqa: E701
import subprocess
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[3]
MODEL_PATH = ROOT / "_models/rvm_mobilenetv3_fp32.onnx"


def create_rvm_session():
    if not MODEL_PATH.is_file():
        raise SystemExit(f"缺 RVM 模型 {MODEL_PATH}，请先运行 python setup.py")
    import onnxruntime as ort
    avail = ort.get_available_providers()
    providers = [p for p in ("CUDAExecutionProvider", "CPUExecutionProvider") if p in avail]
    try:
        return ort.InferenceSession(str(MODEL_PATH), providers=providers or ["CPUExecutionProvider"])
    except Exception as e:
        print(f"⚠️ CUDA 会话创建失败，回退 CPU: {e}", file=sys.stderr)
        return ort.InferenceSession(str(MODEL_PATH), providers=["CPUExecutionProvider"])


def main():
    if len(sys.argv) != 4:
        raise SystemExit("用法: seg_win.py <in.mp4> <W> <H>")
    video, W, H = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    sess = create_rvm_session()
    print(f"RVM providers: {sess.get_providers()}", file=sys.stderr, flush=True)

    ratio = np.array([0.375 if max(W, H) <= 1280 else 0.25], dtype=np.float32)
    rec = [np.zeros((1, 1, 1, 1), dtype=np.float32) for _ in range(4)]

    dec = subprocess.Popen(
        [
            "ffmpeg", "-v", "error", "-i", video,
            "-vf", f"scale={W}:{H},fps=30,format=rgb24",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
        ],
        stdout=subprocess.PIPE,
    )
    frame_bytes = W * H * 3
    out = sys.stdout.buffer
    n = 0
    try:
        while True:
            buf = dec.stdout.read(frame_bytes)
            if not buf or len(buf) < frame_bytes:
                break
            img = np.frombuffer(buf, dtype=np.uint8).reshape(H, W, 3).astype(np.float32) / 255.0
            src = np.transpose(img, (2, 0, 1))[None, ...]  # (1, 3, H, W)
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
            out.write(mask.tobytes())
            n += 1
            if n % 300 == 0:
                print(n, file=sys.stderr, flush=True)
    finally:
        out.flush()
        if dec.stdout:
            dec.stdout.close()
        rc = dec.wait()
        if rc != 0:
            raise SystemExit(f"ffmpeg 解码失败 (exit {rc})")
    print(f"done {n}", file=sys.stderr, flush=True)


if __name__ == "__main__":
    main()
