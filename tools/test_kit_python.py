#!/usr/bin/env python3
"""Python 版本选择的夹具测试：setup.sh 选解释器建 .venv、tools/kit_python.py 自动转到 .venv。

全部用假解释器和临时目录：不联网、不装包、不下载模型、不动真的 .venv 和字体目录。
用法: python3 -m unittest tools/test_kit_python.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

KIT = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True

# 假解释器：回答 setup.sh 的版本检查，-m venv 时把自己拷成 <目录>/bin/python，其余调用只记一笔
FAKE_PYTHON = r'''#!/bin/bash
V="@VERSION@"
echo "$0 $*" >> "$STUB_LOG"
minor=${V#3.}; minor=${minor%%.*}
case "$1" in
  -c) case "$2" in *ensurepip*) [ "$minor" -ge 10 ]; exit $? ;; *) echo "$V" ;; esac ;;
  -m) case "$2" in
        venv) [ -n "$VENV_FAIL" ] && exit 1; mkdir -p "$3/bin" && cp "$0" "$3/bin/python" && ln -sf python "$3/bin/python3" && echo "home = $(dirname "$0")" > "$3/pyvenv.cfg" ;;
        pip) exit "${PIP_EXIT:-0}" ;;
      esac ;;
esac
exit 0
'''


def run(cmd, **kw):
    return subprocess.run([str(c) for c in cmd], capture_output=True, text=True, **kw)


IS_WIN = os.name == "nt"
BIN_DIR = "Scripts" if IS_WIN else "bin"
PY_EXE = "python.exe" if IS_WIN else "python"
PY_CMD = "python.exe" if IS_WIN else "python3"


@unittest.skipIf(IS_WIN, "setup.sh 测试仅用于 POSIX/macOS；Windows 使用 setup.py")
class Setup(unittest.TestCase):
    """setup.sh：默认 python3 是 3.9 时要自己找到 3.10+，建 .venv，依赖和模型都用它。"""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kit-setup-")).resolve()
        self.kit, self.bin, self.home = self.tmp / "kit", self.tmp / "bin", self.tmp / "home"
        self.log = self.tmp / "calls.log"
        self.log.write_text("")
        for d in (self.kit / "skills/remotion-cut/scripts", self.bin, self.home / ".cache/hyperframes/whisper/models"):
            d.mkdir(parents=True)
        shutil.copy2(KIT / "setup.sh", self.kit / "setup.sh")
        (self.kit / "skills/remotion-cut/scripts/rc_model.py").write_text("raise SystemExit('假解释器不会真的执行这里')\n")
        for pack in ("behind-word-viz", "pip-board-viz"):
            (self.kit / "skills" / pack / "assets/fonts").mkdir(parents=True)
            (self.kit / "skills" / pack / "assets/fonts" / f"{pack}.ttf").write_text("font")
        (self.home / ".cache/hyperframes/whisper/models/ggml-small.bin").write_text("model")
        for tool in ("node", "npm", "ffmpeg", "ffprobe", "swift", "whisper-cli"):
            self.stub(tool, "#!/bin/sh\nexit 0\n")
        self.stub("curl", "#!/bin/sh\necho 测试里不准联网 >&2\nexit 1\n")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def stub(self, name, text):
        path = self.bin / name
        path.write_text(text)
        path.chmod(0o755)
        return path

    def python(self, name, version):
        return self.stub(name, FAKE_PYTHON.replace("@VERSION@", version))

    def setup(self, *args, **extra):
        env = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.home), "STUB_LOG": str(self.log), "KIT_PYTHON_DIRS": "", "LANG": "en_US.UTF-8", **extra}
        r = run(["/bin/bash", self.kit / "setup.sh", *args], env=env, cwd=self.tmp)
        return r.returncode, r.stdout + r.stderr

    def calls(self, needle):
        return [line for line in self.log.read_text().splitlines() if needle in line]

    def test_default_39_picks_311_and_builds_venv(self):
        self.python("python3", "3.9.6")
        self.python("python3.11", "3.11.17")
        code, out = self.setup()
        self.assertEqual(code, 0, out)
        self.assertIn("Python 3.11.17", out)
        self.assertIn("已建 .venv", out)
        self.assertTrue(os.access(self.kit / ".venv/bin/python", os.X_OK))
        self.assertEqual(len(self.calls(f"{self.bin}/python3.11 -m venv {self.kit}/.venv")), 1)
        pip = self.calls("-m pip install")
        self.assertEqual(len(pip), 1)
        self.assertTrue(pip[0].startswith(f"{self.kit}/.venv/bin/python "), pip)
        self.assertIn("faster-whisper", pip[0])
        self.assertNotIn("--user", pip[0])
        self.assertNotIn("pycryptodome", pip[0])
        self.assertTrue(self.calls(f"{self.kit}/.venv/bin/python skills/remotion-cut/scripts/rc_model.py"), "转写模型要用 .venv 的解释器准备")
        self.assertFalse([c for c in self.calls(f"{self.bin}/python3 ") if "-m" in c], "3.9 不能拿来建环境或装包")
        self.assertTrue((self.home / "Library/Fonts/behind-word-viz.ttf").is_file())

    def test_newest_version_wins(self):
        for name, version in (("python3", "3.10.1"), ("python3.10", "3.10.1"), ("python3.13", "3.13.2"), ("python3.12", "3.12.2")):
            self.python(name, version)
        code, out = self.setup()
        self.assertEqual(code, 0, out)
        self.assertIn("Python 3.13.2", out)

    def test_homebrew_dir_and_plain_python3_are_searched(self):
        self.python("python3", "3.9.6")
        brew = self.tmp / "brew"
        brew.mkdir()
        fake = brew / "python3.12"
        fake.write_text(FAKE_PYTHON.replace("@VERSION@", "3.12.2"))
        fake.chmod(0o755)
        code, out = self.setup(KIT_PYTHON_DIRS=str(brew))
        self.assertEqual(code, 0, out)
        self.assertIn(f"Python 3.12.2（{fake}）", out)
        shutil.rmtree(self.kit / ".venv")
        self.python("python3", "3.12.9")
        code, out = self.setup()
        self.assertEqual(code, 0, out)
        self.assertIn("Python 3.12.9", out)

    def test_no_310_reports_and_stops(self):
        self.python("python3", "3.9.6")
        code, out = self.setup()
        self.assertEqual(code, 1, out)
        self.assertIn("没找到 Python 3.10 以上", out)
        self.assertIn("python3 是 3.9.6", out)
        self.assertIn("brew install python@3.12", out)
        self.assertIn("请先解决上面的 ❌", out)
        self.assertNotIn("环境就绪", out)
        self.assertFalse((self.kit / ".venv").exists())
        self.assertFalse(self.calls("-m pip"), "低版本不能装依赖")
        self.assertFalse(self.calls("-m venv"))
        self.assertFalse(self.calls("rc_model.py"), "低版本不能去下模型")

    def test_rerun_keeps_existing_venv(self):
        self.python("python3", "3.9.6")
        self.python("python3.11", "3.11.17")
        self.assertEqual(self.setup()[0], 0)
        mark = self.kit / ".venv/installed-by-user.txt"
        mark.write_text("keep")
        (self.bin / "python3.11").unlink()      # 沿用已有环境时不需要再找系统里的解释器
        code, out = self.setup()
        self.assertEqual(code, 0, out)
        self.assertIn("已有的 .venv，沿用", out)
        self.assertTrue(mark.is_file())
        self.assertEqual(len(self.calls("-m venv")), 1, "不能重建")
        self.assertEqual(len(self.calls("-m pip install")), 2)
        self.assertFalse(list(self.kit.glob(".venv.broken-*")))

    def test_broken_venv_is_moved_aside_not_deleted(self):
        self.python("python3", "3.9.6")
        self.python("python3.11", "3.11.17")
        old = self.kit / ".venv/bin"
        old.mkdir(parents=True)
        (old / "python").write_text(FAKE_PYTHON.replace("@VERSION@", "3.9.6"))
        (old / "python").chmod(0o755)
        (self.kit / ".venv/mine.txt").write_text("keep")
        code, out = self.setup()
        self.assertEqual(code, 0, out)
        aside = list(self.kit.glob(".venv.broken-*"))
        self.assertEqual(len(aside), 1, out)
        self.assertEqual((aside[0] / "mine.txt").read_text(), "keep")
        self.assertIn("Python 3.11.17", out)
        self.assertFalse((self.kit / ".venv/mine.txt").exists())

    def test_venv_creation_failure_is_reported(self):
        self.python("python3.11", "3.11.17")
        code, out = self.setup(VENV_FAIL="1")
        self.assertEqual(code, 1, out)
        self.assertIn("建 .venv 失败", out)
        self.assertFalse((self.kit / ".venv").exists())
        self.assertFalse(self.calls("-m pip"))

    def test_pip_failure_is_reported(self):
        self.python("python3.11", "3.11.17")
        code, out = self.setup(PIP_EXIT="1")
        self.assertEqual(code, 1, out)
        self.assertIn("Python 依赖安装失败", out)
        self.assertFalse(self.calls("rc_model.py"))

    def test_jianying_option_kept(self):
        self.python("python3.11", "3.11.17")
        code, out = self.setup("--jianying")
        self.assertEqual(code, 0, out)
        self.assertIn("pycryptodome", self.calls("-m pip install")[0])
        self.assertIn("✅ whisper-cli", out)
        self.assertIn("✅ whisper 模型", out)

    def test_kit_python_override(self):
        self.python("python3.13", "3.13.2")
        other = self.tmp / "other/python3.12"
        other.parent.mkdir()
        other.write_text(FAKE_PYTHON.replace("@VERSION@", "3.12.7"))
        other.chmod(0o755)
        code, out = self.setup(KIT_PYTHON=str(other))
        self.assertEqual(code, 0, out)
        self.assertIn("Python 3.12.7", out)


SCRIPT = '''import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../tools"))
try: import kit_python
except ImportError: pass
import shutil
print("PREFIX=" + os.path.realpath(sys.prefix))
print("ARGS=" + "|".join(sys.argv[1:]))
print("PY3=" + str(shutil.which("python.exe" if os.name == "nt" else "python3")))
'''


@unittest.skipUnless(sys.version_info >= (3, 10), "这组测试要用 3.10+ 的解释器当「够新的那个」来跑")
class Bootstrap(unittest.TestCase):
    """kit_python：有 .venv 就转过去，不用手动激活；渲染助手的子进程不转；没有 .venv 且版本低就报错。"""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="kit-python-")).resolve()
        cls.kit = cls.tmp / "kit"
        (cls.kit / "tools").mkdir(parents=True)
        (cls.kit / "skills/x/scripts").mkdir(parents=True)
        shutil.copy2(KIT / "tools/kit_python.py", cls.kit / "tools/kit_python.py")
        cls.script = cls.kit / "skills/x/scripts/hello.py"
        cls.script.write_text(SCRIPT, encoding="utf-8")
        cls.venv = cls.kit / ".venv"
        cls.base = getattr(sys, "_base_executable", None) or sys.executable
        r = run([cls.base, "-m", "venv", "--without-pip", cls.tmp / "venv-made"])
        assert r.returncode == 0, r.stderr
        cls.env = {k: v for k, v in os.environ.items() if k not in ("RENDER_HELPER", "KIT_PYTHON_REEXEC", "VIRTUAL_ENV")}

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def tearDown(self):
        if self.venv.is_symlink():
            self.venv.unlink()
        shutil.rmtree(self.venv, ignore_errors=True)

    def with_venv(self):
        shutil.copytree(self.tmp / "venv-made", self.venv, symlinks=True)

    def hello(self, *args, python=None, cwd=None, **extra):
        r = run([python or self.base, self.script, *args], env={**self.env, **extra}, cwd=cwd or self.kit)
        out = dict(line.split("=", 1) for line in r.stdout.splitlines() if "=" in line)
        return r, out

    def test_switches_to_venv_without_activation(self):
        self.with_venv()
        r, out = self.hello("a b", "--flag", "中文")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(out["PREFIX"], str(self.venv))
        self.assertEqual(out["ARGS"], "a b|--flag|中文")
        self.assertEqual(out["PY3"].lower() if IS_WIN else out["PY3"],
                         str(self.venv / BIN_DIR / PY_CMD).lower() if IS_WIN else str(self.venv / BIN_DIR / PY_CMD),
                         "脚本再调用的 python 也要是 .venv 的")

    def test_relative_path_from_other_directory(self):
        self.with_venv()
        r = run([self.base, "scripts/hello.py", "x"], env=self.env, cwd=self.kit / "skills/x")
        self.assertIn(f"PREFIX={self.venv}", r.stdout, r.stderr)

    def test_already_in_venv_only_fixes_path(self):
        self.with_venv()
        safe_path = os.path.dirname(self.base) if IS_WIN else "/usr/bin:/bin"
        r, out = self.hello(python=self.venv / BIN_DIR / PY_EXE, PATH=safe_path)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(out["PREFIX"], str(self.venv))
        self.assertEqual(out["PY3"].lower() if IS_WIN else out["PY3"],
                         str(self.venv / BIN_DIR / PY_CMD).lower() if IS_WIN else str(self.venv / BIN_DIR / PY_CMD))

    def test_no_venv_keeps_current_python(self):
        r, out = self.hello("x")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(out["PREFIX"], os.path.realpath(run([self.base, "-c", "import sys; print(sys.prefix)"]).stdout.strip()))

    def test_render_helper_children_never_use_repo_venv(self):
        self.with_venv()
        safe_path = os.path.dirname(self.base) if IS_WIN else "/usr/bin:/bin"
        r, out = self.hello(RENDER_HELPER="1", PATH=safe_path)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotEqual(out["PREFIX"], str(self.venv))
        self.assertNotEqual(out["PY3"].lower() if IS_WIN else out["PY3"],
                            str(self.venv / BIN_DIR / PY_CMD).lower() if IS_WIN else str(self.venv / BIN_DIR / PY_CMD))

    def test_broken_venv_does_not_loop(self):
        (self.venv / BIN_DIR).mkdir(parents=True)
        py_path = self.venv / BIN_DIR / PY_EXE
        if IS_WIN:
            py_path.write_text("not a real exe", encoding="utf-8")
            r, out = self.hello()
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertNotEqual(out["PREFIX"], str(self.venv))
            shutil.copy2(self.base, py_path)
            r, out = self.hello()
            self.assertEqual(r.returncode, 0, r.stderr)
        else:
            py_path.symlink_to(self.tmp / "gone/python3.11")
            r, out = self.hello()
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertNotEqual(out["PREFIX"], str(self.venv))
            py_path.unlink()
            py_path.symlink_to(self.base)       # 能跑但不是虚拟环境：转一次就停
            r, out = self.hello()
            self.assertEqual(r.returncode, 0, r.stderr)

    def test_only_scripts_inside_the_kit_are_switched(self):
        self.with_venv()
        outside = self.tmp / "elsewhere.py"
        outside.write_text(f"import sys\nsys.path.append({str(self.kit / 'tools')!r})\nimport kit_python\nprint('PREFIX=' + sys.prefix)\n", encoding="utf-8")
        r = run([self.base, outside], env=self.env)
        self.assertNotIn(str(self.venv), r.stdout, r.stderr)
        r = run([self.base, "-c", f"import sys\nsys.path.append({str(self.kit / 'tools')!r})\nimport kit_python\nprint('PREFIX=' + sys.prefix)"], env=self.env)
        self.assertNotIn(str(self.venv), r.stdout, r.stderr)

    def test_too_old_without_venv_says_run_setup(self):
        low = self.kit / "skills/x/scripts/low.py"
        low.write_text(SCRIPT + "kit_python.MIN = (99, 0)\nkit_python.ensure()\nprint('不该到这里')\n", encoding="utf-8")
        r = run([self.base, low], env=self.env, cwd=self.kit)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("python setup.py" if IS_WIN else "./setup.sh", r.stderr)
        self.assertIn("Python 99.0 以上", r.stderr)
        self.assertNotIn("不该到这里", r.stdout)

    @unittest.skipUnless(os.access("/usr/bin/python3", os.X_OK), "没有系统自带的 python3")
    def test_real_system_python(self):
        """macOS 自带的 /usr/bin/python3（3.9）：有 .venv 就转过去，没有就报错。"""
        version = run(["/usr/bin/python3", "-c", "import sys; print(sys.version_info >= (3, 10))"]).stdout.strip()
        if version != "False":
            self.skipTest("系统自带的 python3 已经是 3.10+")
        r, out = self.hello(python="/usr/bin/python3")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("./setup.sh", r.stderr)
        self.with_venv()
        r, out = self.hello("x", python="/usr/bin/python3")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(out["PREFIX"], str(self.venv))


class Coverage(unittest.TestCase):
    def scripts(self):
        for tree in ("tools", "skills", "cases"):
            for folder, dirs, files in os.walk(KIT / tree):
                dirs[:] = [d for d in dirs if d not in ("node_modules", "__pycache__", "out", ".git")]
                for name in files:
                    if name.endswith(".py"):
                        yield Path(folder) / name

    def test_every_script_has_the_bootstrap(self):
        """新加脚本别忘了开头那三行，否则在默认 python3 是 3.9 的机器上又会用错版本。"""
        skip = {"kit_python.py", "render_helper.py"}
        missing, wrong = [], []
        for path in self.scripts():
            if path.name in skip or path.name.startswith("test_"):
                continue
            text = path.read_text(encoding="utf-8")
            if "import kit_python" not in text:
                missing.append(str(path.relative_to(KIT)))
            elif path.parent != KIT / "tools":
                up = "/".join([".."] * (len(path.relative_to(KIT).parts) - 1)) + "/tools"
                if f'"{up}"' not in text:
                    wrong.append(str(path.relative_to(KIT)))
        self.assertFalse(missing, f"没有 kit_python 引导：{missing}")
        self.assertFalse(wrong, f"到 tools/ 的相对路径不对：{wrong}")

    def test_render_helper_does_not_use_repo_venv(self):
        text = (KIT / "tools/render_helper.py").read_text(encoding="utf-8")
        self.assertNotIn("import kit_python", text, "助手在沙箱外，不能转到仓库里的 .venv")

    def test_venv_is_ignored_by_git(self):
        lines = (KIT / ".gitignore").read_text(encoding="utf-8").split()
        self.assertIn(".venv/", lines)
        self.assertIn(".venv.broken-*/", lines)


if __name__ == "__main__":
    unittest.main()
