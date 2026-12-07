#!/usr/bin/env python3
"""Windows / cross-platform setup for weiyu-vibevideo-skills-win.

Creates .venv, installs Python + CUDA GPU dependencies, caches faster-whisper,
RobustVideoMatting (RVM) and YuNet ONNX models, and verifies toolchain & GPU readiness.

Usage:
  python setup.py [--cpu]
"""
import argparse
import os
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
IS_WIN = os.name == "nt"
BIN_DIR = "Scripts" if IS_WIN else "bin"
PY_NAME = "python.exe" if IS_WIN else "python"
VENV = ROOT / ".venv"
VPY = VENV / BIN_DIR / PY_NAME
MODELS_DIR = ROOT / "_models"

BASE_PKGS = [
    "numpy",
    "pillow",
    "fonttools",
    "brotli",
    "faster-whisper",
    "jieba",
    "opencc-python-reimplemented",
    "opencv-python",
]

GPU_PKGS = [
    "onnxruntime-gpu[cuda,cudnn]",
    "nvidia-cublas-cu12",
]

CPU_PKGS = [
    "onnxruntime",
]

MODEL_FILES = {
    "rvm_mobilenetv3_fp32.onnx": {
        "urls": [
            "https://github.com/PeterL1n/RobustVideoMatting/releases/download/v1.0.0/rvm_mobilenetv3_fp32.onnx",
        ],
        "min_bytes": 5_000_000,
    },
    "face_detection_yunet_2023mar.onnx": {
        "urls": [
            "https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx",
            "https://raw.githubusercontent.com/opencv/opencv_zoo/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx",
        ],
        "min_bytes": 100_000,
    },
}


def check_cmd(name, hint):
    path = shutil.which(name)
    if path:
        print(f"✅ {name}: {path}")
        return True
    print(f"❌ 缺 {name}: {hint}")
    return False


def venv_python_ok(py_path):
    if not py_path.is_file():
        return False
    r = subprocess.run(
        [str(py_path), "-c", "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)"],
        capture_output=True,
    )
    return r.returncode == 0


def ensure_venv():
    if sys.version_info < (3, 10):
        raise SystemExit(f"❌ 需要 Python 3.10+，当前 {sys.version.split()[0]} ({sys.executable})")
    if VENV.exists():
        if venv_python_ok(VPY):
            print(f"✅ 沿用已有 .venv: {VPY}")
            return
        aside = ROOT / f".venv.broken-{os.getpid()}"
        shutil.move(str(VENV), str(aside))
        print(f"⚠️ 原 .venv 不可用，已移至 {aside.name}")
    print(f"创建虚拟环境 .venv (使用 {sys.executable})...")
    subprocess.run([sys.executable, "-m", "venv", str(VENV)], check=True)
    if not venv_python_ok(VPY):
        raise SystemExit("❌ 创建 .venv 失败")
    print(f"✅ 已建 .venv: {VPY}")


def has_nvidia_gpu():
    smi = shutil.which("nvidia-smi")
    if not smi:
        return False
    r = subprocess.run([smi, "--query-gpu=name", "--format=csv,noheader"], capture_output=True, text=True)
    return r.returncode == 0 and bool(r.stdout.strip())


def download_file(urls, dest, min_bytes):
    if dest.is_file() and dest.stat().st_size >= min_bytes:
        print(f"✅ 模型已缓存: {dest.name} ({dest.stat().st_size / 1e6:.2f} MB)")
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    last_err = None
    for url in urls:
        try:
            print(f"下载 {dest.name} ← {url} ...", flush=True)
            req = urllib.request.Request(url, headers={"User-Agent": "weiyu-vibevideo-skills-win/1.0"})
            with urllib.request.urlopen(req, timeout=180) as resp, open(tmp, "wb") as f:
                shutil.copyfileobj(resp, f)
            if tmp.stat().st_size < min_bytes:
                raise RuntimeError(f"文件过小 ({tmp.stat().st_size} bytes)")
            os.replace(tmp, dest)
            print(f"✅ 下载完成: {dest.name} ({dest.stat().st_size / 1e6:.2f} MB)")
            return
        except Exception as e:
            last_err = e
            if tmp.exists():
                tmp.unlink()
    raise SystemExit(f"❌ 下载 {dest.name} 失败: {last_err}")


def verify_runtime():
    code = r"""
import os, sys
sys.path.insert(0, os.path.join(os.getcwd(), "tools"))
import kit_python
kit_python._register_nvidia_dlls()
import cv2
import numpy as np
import onnxruntime as ort
import ctranslate2
providers = ort.get_available_providers()
print("ORT providers:", providers)
print("CUDAExecutionProvider:", "CUDAExecutionProvider" in providers)
print("ctranslate2 cuda devices:", ctranslate2.get_cuda_device_count())
rvm_path = os.path.join("_models", "rvm_mobilenetv3_fp32.onnx")
sess = ort.InferenceSession(rvm_path, providers=[p for p in ("CUDAExecutionProvider", "CPUExecutionProvider") if p in providers])
print("RVM active providers:", sess.get_providers())
yunet_path = os.path.join("_models", "face_detection_yunet_2023mar.onnx")
det = cv2.FaceDetectorYN.create(yunet_path, "", (540, 960), 0.6, 0.3)
print("YuNet ready:", det is not None)
"""
    r = subprocess.run([str(VPY), "-c", code], cwd=str(ROOT), text=True)
    if r.returncode != 0:
        raise SystemExit("❌ 运行时自检失败")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cpu", action="store_true", help="强制安装 CPU 版依赖（跳过 CUDA）")
    args = ap.parse_args()

    ok = True
    ok &= check_cmd("node", "安装 Node 18+")
    ok &= check_cmd("npm", "安装 Node 18+")
    ok &= check_cmd("ffmpeg", "安装 FFmpeg")
    ok &= check_cmd("ffprobe", "安装 FFprobe")
    ok &= check_cmd("git", "安装 Git")
    if not ok:
        raise SystemExit("❌ 请先安装缺少的基础工具")

    ensure_venv()
    use_gpu = (not args.cpu) and has_nvidia_gpu()
    pkgs = BASE_PKGS + (GPU_PKGS if use_gpu else CPU_PKGS)
    print(f"安装 Python 依赖 ({'GPU CUDA' if use_gpu else 'CPU'}) ...", flush=True)
    subprocess.run([str(VPY), "-m", "pip", "install", "--upgrade", "pip", "--quiet"], check=True)
    subprocess.run([str(VPY), "-m", "pip", "install", *pkgs], check=True)
    if use_gpu:
        # faster-whisper 会拉入 CPU 版 onnxruntime 并覆盖 onnxruntime-gpu 的 CUDA 文件，须清理后重装 onnxruntime-gpu
        subprocess.run([str(VPY), "-m", "pip", "uninstall", "-y", "onnxruntime"], check=False)
        subprocess.run([str(VPY), "-m", "pip", "install", "--force-reinstall", "--no-deps", "onnxruntime-gpu"], check=True)
    print("✅ Python 依赖安装完成")

    # 预下载 faster-whisper small
    subprocess.run([str(VPY), str(ROOT / "skills/remotion-cut/scripts/rc_model.py")], cwd=str(ROOT), check=True)

    # 下载 RVM 抠像模型 & YuNet 人脸模型
    MODELS_DIR.mkdir(exist_ok=True)
    for name, info in MODEL_FILES.items():
        download_file(info["urls"], MODELS_DIR / name, info["min_bytes"])

    # 检查字体资源完整性（Remotion 渲染通过 public/fonts/*.woff2 子集，无需系统级安装）
    for pack in ("behind-word-viz", "pip-board-viz"):
        fdir = ROOT / "skills" / pack / "assets/fonts"
        fonts = list(fdir.glob("*")) if fdir.is_dir() else []
        print(f"✅ {pack} 字体资源: {[f.name for f in fonts]}")

    (ROOT / "work").mkdir(exist_ok=True)
    (ROOT / "projects").mkdir(exist_ok=True)

    verify_runtime()
    print("\n✅ Windows 环境初始化完成。后续脚本请使用 .venv\\Scripts\\python.exe 运行（或通过 tools/kit_python.py 自动跳转）。")


if __name__ == "__main__":
    main()
