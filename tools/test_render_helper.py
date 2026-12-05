#!/usr/bin/env python3
"""render_helper.py / render_request.py 的夹具测试。

在临时目录里现搭一个小工具包（git 仓库）、一个假的依赖仓（假 remotion，用 node 跑）和真的助手进程，
不联网、不起 Chromium、不渲染。用法: python3 tools/test_render_helper.py [-v]
依赖: git、node。
"""
import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

KIT = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(KIT / "tools"))
import render_helper as RH  # noqa: E402

QUIET = open(os.devnull, "w")
TOOLS = ("render_helper.py", "render_request.py", "render_helper_loopback.cjs", "render_helper.lock.json", "gate.py")
FAKE_REMOTION = r'''// 假 remotion：按工程里的 fake_* 文件决定行为
const fs = require("fs"), cp = require("child_process"), path = require("path");
const a = process.argv.slice(2), has = (f) => fs.existsSync(f), start = Date.now() / 1000;
fs.writeFileSync("fake_env.txt", Object.entries(process.env).map(([k, v]) => k + "=" + v).join("\n"));
if (has("fake_children")) fs.writeFileSync("fake_child.pid", String(cp.spawn("/bin/sleep", ["300"], { stdio: "ignore" }).pid));
if (has("fake_detached")) {
  const c = cp.spawn("/bin/sleep", ["300"], { stdio: "ignore", detached: true });
  c.unref();
  fs.writeFileSync("fake_detached.pid", String(c.pid));
}
const wait = has("fake_sleep") ? parseFloat(fs.readFileSync("fake_sleep", "utf8")) : has("fake_detached") ? 1.5 : 0;
setTimeout(() => {
  if (has("fake_exit")) { console.error("fake failure"); process.exit(parseInt(fs.readFileSync("fake_exit", "utf8"), 10)); }
  if (a[0] === "still") { fs.mkdirSync(path.dirname(a[3]), { recursive: true }); fs.writeFileSync(a[3], "image"); console.log(`rendered ${a[2]} -> ${a[3]}`); }
  fs.appendFileSync("fake_runs.txt", start + "\n" + Date.now() / 1000 + "\n");
  process.exit(0);
}, wait * 1000);
'''


def sh(*cmd, cwd=None, env=None):
    return subprocess.run([str(c) for c in cmd], cwd=cwd, env=env, capture_output=True, text=True)


class Env:
    tmp = kit = state = store = helper = log = None

    @classmethod
    def up(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="render-helper-test-")).resolve()
        cls.kit, cls.state = cls.tmp / "kit", cls.tmp / "state"
        (cls.kit / "tools").mkdir(parents=True)
        for name in TOOLS:
            shutil.copy2(KIT / "tools" / name, cls.kit / "tools" / name)
        for pack in ("behind-word-viz", "pip-board-viz"):
            shutil.copytree(KIT / "skills" / pack / "scripts", cls.kit / "skills" / pack / "scripts", ignore=shutil.ignore_patterns("faces", "__pycache__"))
            template = cls.kit / "skills" / pack / "assets/template"
            template.mkdir(parents=True)
            for f in (KIT / "skills" / pack / "assets/template").iterdir():
                if f.is_file():
                    shutil.copy2(f, template / f.name)
        (cls.kit / "cases").mkdir()
        (cls.kit / "cases/README.md").write_text("fixture\n")
        (cls.kit / ".gitignore").write_text(".render-helper/\nprojects/\n")
        git = ["git", "-C", cls.kit, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false"]
        for args in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "fixture"]):
            r = sh(*git, *args)
            assert r.returncode == 0, r.stderr
        key = hashlib.sha256((cls.kit / "tools/render_helper.lock.json").read_bytes()).hexdigest()[:12]
        cls.store = cls.state / "store" / key
        cli = cls.store / RH.REMOTION_CLI
        cli.parent.mkdir(parents=True)
        cli.write_text(FAKE_REMOTION)
        (cls.store / "node_modules/.bin").mkdir()
        (cls.store / "node_modules/.bin/remotion").symlink_to("../@remotion/cli/remotion-cli.js")
        (cls.store / ".ok").write_text("{}\n")
        (cls.kit / "projects").mkdir()
        cls.start()

    @classmethod
    def start(cls):
        env = dict(os.environ, HOME=str(cls.tmp / "home"), GH_TOKEN="secret-token-value", TMPDIR=str(cls.tmp))
        (cls.tmp / "home").mkdir(exist_ok=True)
        cls.log = open(cls.tmp / "helper.log", "ab")
        cls.helper = subprocess.Popen([sys.executable, cls.kit / "tools/render_helper.py", "--state", cls.state, "--no-install", "--allow-output", cls.tmp / "allowed"],
                                      env=env, stdout=cls.log, stderr=subprocess.STDOUT, start_new_session=True)
        beat = cls.kit / ".render-helper/heartbeat.json"
        for _ in range(100):
            if beat.is_file() and time.time() - json.loads(beat.read_text())["time"] < 5:
                return
            if cls.helper.poll() is not None:
                break
            time.sleep(0.1)
        raise RuntimeError("helper 没起来：" + (cls.tmp / "helper.log").read_text())

    @classmethod
    def stop(cls):
        if cls.helper and cls.helper.poll() is None:
            cls.helper.send_signal(signal.SIGTERM)
            try:
                cls.helper.wait(15)
            except subprocess.TimeoutExpired:
                os.killpg(cls.helper.pid, signal.SIGKILL)
        if cls.log:
            cls.log.close()

    @classmethod
    def down(cls):
        cls.stop()
        shutil.rmtree(cls.tmp, ignore_errors=True)


def setUpModule():
    Env.up()


def tearDownModule():
    Env.down()


class Case(unittest.TestCase):
    n = 0

    def setUp(self):
        Case.n += 1
        self.name = f"p{Case.n}"
        self.rel = f"projects/{self.name}"
        self.p = self.project(self.name)

    def tearDown(self):
        shutil.rmtree(self.p, ignore_errors=True)

    def project(self, name, style="behind-word-viz", install=True):
        p = Env.kit / "projects" / name
        (p / "src").mkdir(parents=True)
        template = Env.kit / "skills" / style / "assets/template"
        for f in template.iterdir():
            shutil.copy2(f, p / f.name)
        (p / "src/index.ts").write_text("export {};\n")
        if style == "pip-board-viz":
            (p / "src/pipkit.tsx").write_text("export {};\n")
        if install:
            code, out = self.request("install", f"projects/{name}")
            self.assertEqual(code, 0, out)
        return p

    def request(self, *args):
        r = sh(sys.executable, Env.kit / "tools/render_request.py", *args, cwd=Env.kit)
        return r.returncode, r.stdout + r.stderr

    def raw(self, req, wait=20):
        """绕过 render_request.py，直接往队列里放一个请求文件。"""
        job_id = req.get("id") or time.strftime("%Y%m%d-%H%M%S") + "-" + os.urandom(4).hex()
        req = {"v": 1, "id": job_id, **req}
        (Env.kit / ".render-helper/requests" / f"{job_id}.json").write_text(json.dumps(req, ensure_ascii=False))
        return self.result_of(job_id, wait)

    def result_of(self, job_id, wait=20):
        result = Env.kit / ".render-helper/results" / f"{job_id}.json"
        end = time.time() + wait
        while time.time() < end:
            if result.is_file():
                try:
                    return json.loads(result.read_text())
                except ValueError:
                    pass
            time.sleep(0.1)
        self.fail("助手没有给出结果")

    def still(self, *extra):
        return self.request("still", self.rel, "--comp", "C1-测试", "--frame", "3", *extra)

    def rejected(self, req, needle):
        record = self.raw(req)
        self.assertEqual(record["state"], "rejected", record)
        self.assertEqual(record["exit_code"], 64)
        self.assertIn(needle, record["reason"])
        return record


class Happy(Case):
    def test_still_runs_and_prints_real_log(self):
        code, out = self.still()
        self.assertEqual(code, 0, out)
        self.assertIn("rendered C1-测试 -> out/stills/C1-测试-3.png", out)
        self.assertTrue((self.p / "out/stills/C1-测试-3.png").is_file())

    def test_status(self):
        code, out = self.request("status")
        self.assertEqual(code, 0, out)
        self.assertIn("渲染助手在运行", out)

    def test_minimal_environment(self):
        self.assertEqual(self.still()[0], 0)
        text = (self.p / "fake_env.txt").read_text()
        env = dict(l.split("=", 1) for l in text.splitlines() if "=" in l)
        self.assertNotIn("GH_TOKEN", env)
        self.assertNotIn("secret-token-value", text)
        self.assertTrue(env["HOME"].startswith(str(Env.state)))
        self.assertIn("render_helper_loopback.cjs", env["NODE_OPTIONS"])
        self.assertEqual(env["npm_config_offline"], "true")
        self.assertEqual(env["RENDER_HELPER"], "1")
        allowed = {"PATH", "HOME", "TMPDIR", "LANG", "LC_ALL", "SHELL", "USER", "LOGNAME", "PYTHONUSERBASE", "PYTHONDONTWRITEBYTECODE", "PYTHONIOENCODING", "NODE_OPTIONS", "RENDER_HELPER",
                   "npm_config_offline", "npm_config_update_notifier", "npm_config_fund", "npm_config_audit", "PWD", "OLDPWD", "SHLVL", "_", "__CF_USER_TEXT_ENCODING"}
        self.assertFalse(set(env) - allowed, set(env) - allowed)

    def test_one_job_at_a_time(self):
        (self.p / "fake_sleep").write_text("1")
        a = self.request("still", self.rel, "--comp", "A", "--frame", "1", "--no-wait")[1].strip()
        b = self.request("still", self.rel, "--comp", "B", "--frame", "1", "--no-wait")[1].strip()
        for job in (a, b):
            self.assertEqual(self.request("wait", job)[0], 0)
        t = [float(x) for x in (self.p / "fake_runs.txt").read_text().split()]
        self.assertEqual(len(t), 4)
        self.assertLessEqual(t[1], t[2] + 0.05, "第二个任务在第一个结束前就开始了")

    def test_install_replaces_whatever_was_there(self):
        shutil.rmtree(self.p / "node_modules")
        (self.p / "node_modules/evil").mkdir(parents=True)
        self.assertEqual(self.still()[0], 64)
        code, out = self.request("install", self.rel)
        self.assertEqual(code, 0, out)
        self.assertFalse((self.p / "node_modules/evil").exists())
        self.assertFalse((self.p / "node_modules").is_symlink())
        self.assertEqual(self.still()[0], 0)


class Allowlist(Case):
    def test_unknown_action(self):
        code, out = self.request("shell", self.rel)
        self.assertEqual(code, 64, out)
        self.assertIn("不在白名单里的动作", out)

    def test_arbitrary_command_fields(self):
        self.rejected({"action": "still", "project": self.rel, "args": {"comp": "C1", "frame": 1}, "cmd": "touch /tmp/pwned"}, "不认识的字段")
        self.rejected({"action": "still", "project": self.rel, "args": {"comp": "C1", "frame": 1, "argv": ["sh", "-c", "id"]}}, "不接受这些参数")
        self.rejected({"action": "review", "project": self.rel, "args": {"specs": ["C1-片:c1"], "env": {"X": "1"}}}, "不接受这些参数")

    def test_bad_composition_and_frames(self):
        for comp in ("C1; touch x", "$(id)", "--props=x", "a/b", "C1 x", ""):
            self.rejected({"action": "still", "project": self.rel, "args": {"comp": comp, "frame": 1}}, "comp 不合规")
        for frame in (-1, 1.5, "3", True, 10 ** 9):
            self.rejected({"action": "still", "project": self.rel, "args": {"comp": "C1", "frame": frame}}, "frame")
        self.rejected({"action": "review", "project": self.rel, "args": {"specs": ["C1-片:../c1"]}}, "不合规")
        self.rejected({"action": "review", "project": self.rel, "args": {"specs": ["C1-片:c1; id"]}}, "不合规")
        self.rejected({"action": "matte", "project": self.rel, "args": {"clip": "c1/../../x"}}, "clip 不合规")

    def test_schema(self):
        self.rejected({"action": "still", "project": self.rel, "args": {"frame": 1}}, "缺参数")
        self.rejected({"action": "still", "project": self.rel, "args": ["x"]}, "args 要是对象")
        self.rejected({"action": "still", "project": self.rel, "args": {"comp": "C1", "frame": 1}, "timeout": 10 ** 7}, "timeout")
        self.rejected({"v": 2, "action": "still", "project": self.rel, "args": {"comp": "C1", "frame": 1}}, "版本")
        self.rejected({"action": "qa", "project": self.rel, "args": {"range": [0, 10, 0.001]}}, "步长")
        self.rejected({"action": "studio-list", "project": self.rel}, "不带工程")

    def test_wrong_style(self):
        self.rejected({"action": "qa", "project": self.rel, "args": {"secs": [1]}}, "只用于圆窗关系图工程")
        self.rejected({"action": "render-chunks", "project": self.rel}, "只用于圆窗关系图工程")

    def test_not_json_and_id_mismatch(self):
        job = "20260101-000000-aaaaaaaa"
        (Env.kit / ".render-helper/requests" / f"{job}.json").write_text("{not json")
        self.assertIn("JSON", self.result_of(job)["reason"])
        other = "20260101-000000-bbbbbbbb"
        (Env.kit / ".render-helper/requests" / f"{other}.json").write_text(json.dumps({"v": 1, "id": job, "action": "studio-list"}))
        self.assertIn("不一致", self.result_of(other)["reason"])

    def test_export_needs_gate_and_confirmation(self):
        spec = {"out_dir": str(self.p / "out/成片"), "specs": ["C1-片:成片"]}
        record = self.rejected({"action": "export", "project": self.rel, "args": spec}, "闸门")
        self.assertIn("plan", record["reason"])
        self.seal_through_package()
        self.rejected({"action": "export", "project": self.rel, "args": spec}, "user_confirmed_export.txt")
        time.sleep(0.05)
        (self.p / "_gate/user_confirmed_export.txt").write_text("用户已确认导出\n")
        self.rejected({"action": "export", "project": self.rel, "args": spec}, "不是转述")
        (self.p / "_gate/user_confirmed_export.txt").write_text("导出吧\n")
        h = RH.Helper(Env.kit, Env.tmp / "state-unit", out=QUIET)
        h.snap = Env.kit
        self.assertIsNone(h.export_problem(self.p), "戳记有效、有原话时放行")
        (self.p / "evidence.txt").write_text("changed\n")
        self.assertIn("文件改过", h.export_problem(self.p))

    def seal_through_package(self):
        """用闸门自己的函数给夹具工程盖 plan→package 戳记（只为测助手的导出前置条件）。"""
        sys.path.insert(0, str(Env.kit / "tools"))
        import gate as GATE
        (self.p / "_gate").mkdir(exist_ok=True)
        (self.p / "evidence.txt").write_text("x\n")
        prev = None
        for stage in ("plan", "cut", "preview", "package"):
            g = GATE.Gate(self.p, stage)
            g.files.add("evidence.txt")
            GATE.write_stamp(g, prev, {})
            prev = json.loads((self.p / "_gate" / f"{stage}.json").read_text())["seal"]


class Paths(Case):
    def test_project_traversal(self):
        for project in ("projects/../tools", f"projects/{self.name}/../../tools", "/etc", "projects/", "projects", f"projects/{self.name}/src", "projects/.hidden",
                        "tools", f"./projects/{self.name}", "projects/a\nb", None, 5):
            self.rejected({"action": "still", "project": project, "args": {"comp": "C1", "frame": 1}}, "project 要写成")
        self.rejected({"action": "still", "project": "projects/不存在", "args": {"comp": "C1", "frame": 1}}, "工程不存在")

    def test_output_traversal(self):
        for out in ("../x.png", "out/../../x.png", "/tmp/x.png", "out/.hidden.png", "out//x.png"):
            self.rejected({"action": "still", "project": self.rel, "args": {"comp": "C1", "frame": 1, "out": out}}, "out")
        self.rejected({"action": "still", "project": self.rel, "args": {"comp": "C1", "frame": 1, "out": "src/x.png"}}, "out/ 或 _work/")
        self.rejected({"action": "cover-seg", "project": self.rel, "args": {"image": "../a.png", "mask": "_work/m.png"}}, "image")
        self.rejected({"action": "cover-seg", "project": self.rel, "args": {"image": "src/a.png", "mask": "_work/m.png"}}, "_work/")
        self.rejected({"action": "to-sdr", "project": self.rel, "args": {"input": "relative.mov", "out": "_work/sdr.mp4"}}, "绝对路径")
        self.rejected({"action": "to-sdr", "project": self.rel, "args": {"input": str(self.p / "package.json"), "out": "src/sdr.mp4"}}, "_work/")
        self.rejected({"action": "to-sdr", "project": self.rel, "args": {"input": str(self.p / "package.json"), "out": "_work/../../sdr.mp4"}}, "out")

    def test_export_output_dir_must_be_allowed(self):
        outside = Env.tmp / "elsewhere"
        self.rejected({"action": "export", "project": self.rel, "args": {"out_dir": str(outside), "specs": ["C1-片:成片"]}}, "--allow-output")
        self.rejected({"action": "export", "project": self.rel, "args": {"out_dir": str(self.p / "out/../../../x"), "specs": ["C1-片:成片"]}}, "--allow-output")
        self.rejected({"action": "export", "project": self.rel, "args": {"out_dir": str(self.p / "node_modules/x"), "specs": ["C1-片:成片"]}}, "--allow-output")
        self.assertFalse(outside.exists())
        # 允许的目录过了路径检查，才会走到闸门检查
        self.rejected({"action": "export", "project": self.rel, "args": {"out_dir": str(Env.tmp / "allowed/片"), "specs": ["C1-片:成片"]}}, "闸门")
        self.rejected({"action": "export", "project": self.rel, "args": {"out_dir": str(self.p / "out/成片"), "specs": ["C1-片:../成片"]}}, "不合规")

    def test_project_symlink(self):
        real = Env.tmp / "outside-project"
        shutil.copytree(self.p, real, symlinks=True)
        link = Env.kit / "projects/linked"
        link.symlink_to(real)
        try:
            self.rejected({"action": "still", "project": "projects/linked", "args": {"comp": "C1", "frame": 1}}, "不能是符号链接")
        finally:
            link.unlink()
            shutil.rmtree(real)

    def test_symlink_inside_project_pointing_out(self):
        target = Env.tmp / "victim"
        target.mkdir(exist_ok=True)
        (target / "keep.txt").write_text("keep")
        (self.p / "out").symlink_to(target)
        code, out = self.still()
        self.assertEqual(code, 64, out)
        self.assertIn("指向外面的符号链接", out)
        self.assertEqual(sorted(x.name for x in target.iterdir()), ["keep.txt"])
        (self.p / "out").unlink()
        (self.p / "_work").mkdir()
        (self.p / "_work/inner").symlink_to(self.p / "src")      # 指向工程内的可以
        self.assertEqual(self.still()[0], 0)

    def test_queue_dirs_replaced_by_symlinks_are_not_followed(self):
        root = Env.tmp / "queue-kit"
        outside = Env.tmp / "queue-outside"
        outside.mkdir()
        (root / ".render-helper").mkdir(parents=True)
        (root / ".render-helper/results").symlink_to(outside)
        q = RH.Queue(root)
        with self.assertRaises(OSError):
            q.write_json("results", "20260101-000000-aaaaaaaa.json", {"x": 1})
        self.assertEqual(list(outside.iterdir()), [])
        (root / ".render-helper/results").unlink()
        (root / ".render-helper/results").mkdir()
        victim = outside / "victim.txt"
        victim.write_text("keep")
        (root / ".render-helper/results/20260101-000000-aaaaaaaa.json").symlink_to(victim)
        q.write_json("results", "20260101-000000-aaaaaaaa.json", {"x": 1})
        self.assertEqual(victim.read_text(), "keep")
        self.assertFalse((root / ".render-helper/results/20260101-000000-aaaaaaaa.json").is_symlink())
        (root / ".render-helper/logs").mkdir()
        (root / ".render-helper/logs/a.log").symlink_to(victim)
        os.close(q.open_log("a.log"))
        self.assertEqual(victim.read_text(), "keep")
        (root / ".render-helper/requests").mkdir()
        (root / ".render-helper/requests/r.json").symlink_to(victim)
        with self.assertRaises(OSError):
            q.read("requests", "r.json")

    def test_state_dir_must_be_outside_repo(self):
        with self.assertRaises(SystemExit):
            RH.Helper(Env.kit, Env.kit / ".render-helper/state")


class Integrity(Case):
    def tamper(self, path, check):
        original = path.read_bytes()
        try:
            path.write_bytes(original + b"\n# tampered\n")
            check()
        finally:
            path.write_bytes(original)

    def test_tampered_tool_script(self):
        def check():
            code, out = self.still()
            self.assertEqual(code, 64, out)
            self.assertIn("不一致", out)
            self.assertIn("skills/behind-word-viz/scripts/review.sh", out)
        self.tamper(Env.kit / "skills/behind-word-viz/scripts/review.sh", check)
        self.assertEqual(self.still()[0], 0, "恢复后应该能跑")

    def test_tampered_helper_gate_template(self):
        for rel in ("tools/gate.py", "tools/render_helper.py", "tools/render_helper_loopback.cjs", "skills/pip-board-viz/assets/template/qa.mjs"):
            self.tamper(Env.kit / rel, lambda: self.assertEqual(self.still()[0], 64, rel))

    def test_tool_replaced_by_symlink_or_deleted(self):
        path = Env.kit / "skills/behind-word-viz/scripts/export.sh"
        backup = Env.tmp / "export.bak"
        shutil.copy2(path, backup)
        try:
            path.unlink()
            self.assertEqual(self.still()[0], 64)
            path.symlink_to(backup)
            self.assertEqual(self.still()[0], 64)
        finally:
            if path.is_symlink() or path.exists():
                path.unlink()
            shutil.copy2(backup, path)
        self.assertEqual(self.still()[0], 0)

    def test_helper_runs_snapshot_not_working_tree(self):
        """助手执行的是快照里的脚本：仓库里的同名脚本被换掉，也只会拒绝，不会被执行。"""
        marker = Env.tmp / "pwned"
        path = Env.kit / "skills/behind-word-viz/scripts/review.sh"
        original = path.read_bytes()
        try:
            path.write_text(f"#!/bin/zsh\ntouch {marker}\n")
            record = self.raw({"action": "review", "project": self.rel, "args": {"specs": ["C1-片:c1"]}})
            self.assertEqual(record["state"], "rejected")
        finally:
            path.write_bytes(original)
        self.assertFalse(marker.exists())

    def test_tampered_project_config(self):
        for rel in ("remotion.config.ts", "package.json"):
            def check():
                code, out = self.still()
                self.assertEqual(code, 64, out)
                self.assertIn(f"{rel} 和风格模板不一致", out)
            self.tamper(self.p / rel, check)
        (self.p / "remotion.config.ts").unlink()
        self.assertEqual(self.still()[0], 64)

    def test_tampered_pip_scripts(self):
        p = self.project(self.name + "-pip", "pip-board-viz")
        try:
            for rel in ("qa.mjs", "render_chunks.sh", "scripts_subset.sh"):
                original = (p / rel).read_bytes()
                (p / rel).write_bytes(original + b"\n// x\n")
                self.rejected({"action": "qa", "project": f"projects/{p.name}", "args": {"secs": [1]}}, f"{rel} 和风格模板不一致")
                (p / rel).write_bytes(original)
        finally:
            shutil.rmtree(p)

    def test_foreign_lockfile_env_and_extra_config(self):
        for rel in ("yarn.lock", "pnpm-lock.yaml", ".env", ".env.local", "remotion.config.js"):
            (self.p / rel).write_text("x\n")
            code, out = self.still()
            self.assertEqual(code, 64, rel + out)
            (self.p / rel).unlink()
        (self.p / "package-lock.json").write_text(json.dumps({"name": "x", "packages": {"": {"name": "x"}, "node_modules/evil": {"version": "1.0.0"}}}))
        code, out = self.still()
        self.assertEqual(code, 64, out)
        self.assertIn("package-lock.json", out)
        lock = json.loads((Env.kit / "tools/render_helper.lock.json").read_text())
        lock["name"] = lock["packages"][""]["name"] = "behind-word-viz-project"
        (self.p / "package-lock.json").write_text(json.dumps(lock))
        self.assertEqual(self.still()[0], 0, "和助手锁文件一致（只差名字）的可以")

    def test_untrusted_or_modified_node_modules(self):
        cli = self.p / RH.REMOTION_CLI
        st = cli.stat()
        original = cli.read_bytes()
        cli.write_bytes(original.replace(b"image", b"imagE"))            # 同样大小，再把修改时间改回去
        os.utime(cli, ns=(st.st_atime_ns, st.st_mtime_ns))
        self.assertEqual((cli.stat().st_size, cli.stat().st_mtime_ns), (st.st_size, st.st_mtime_ns))
        code, out = self.still()
        self.assertEqual(code, 64, out)
        self.assertIn("被改过", out)
        self.assertIn("render_request.py install", out)
        self.assertEqual(self.request("install", self.rel)[0], 0)
        self.assertEqual(self.still()[0], 0)
        (self.p / "node_modules/extra.js").write_text("x")
        self.assertEqual(self.still()[0], 64, "多出文件也算改过")
        shutil.rmtree(self.p / "node_modules")
        code, out = self.still()
        self.assertEqual(code, 64, out)
        self.assertIn("render_request.py install", out)
        (self.p / "node_modules").symlink_to(Env.store / "node_modules")
        self.assertEqual(self.still()[0], 64, "链接到依赖仓也不认，必须是助手克隆的")
        (self.p / "node_modules").unlink()
        shutil.copytree(Env.store / "node_modules", self.p / "node_modules", symlinks=True)
        self.assertEqual(self.still()[0], 64, "自己拷一份内容相同的也不认")

    def test_templates_match_helper_lock(self):
        lock = json.loads((KIT / "tools/render_helper.lock.json").read_text())["packages"][""]
        for pack in ("behind-word-viz", "pip-board-viz"):
            pkg = json.loads((KIT / "skills" / pack / "assets/template/package.json").read_text())
            self.assertEqual(pkg["dependencies"], lock["dependencies"], pack)
            self.assertEqual(pkg["devDependencies"], lock["devDependencies"], pack)
            self.assertNotIn("preinstall", pkg.get("scripts", {}))
            self.assertNotIn("postinstall", pkg.get("scripts", {}))


class Failures(Case):
    def test_exit_code_propagates(self):
        (self.p / "fake_exit").write_text("7")
        code, out = self.still()
        self.assertEqual(code, 7, out)
        self.assertIn("fake failure", out)
        self.assertIn("退出码 7", out)

    def test_timeout_kills_process_group(self):
        (self.p / "fake_sleep").write_text("60")
        (self.p / "fake_children").write_text("1")
        started = time.time()
        code, out = self.still("--timeout", "2")
        self.assertEqual(code, 124, out)
        self.assertLess(time.time() - started, 30)
        self.assertIn("超过 2 秒", out)
        pid = int((self.p / "fake_child.pid").read_text())
        time.sleep(0.5)
        with self.assertRaises(ProcessLookupError):
            os.kill(pid, 0)
        (self.p / "fake_sleep").unlink()
        (self.p / "fake_children").unlink()
        self.assertEqual(self.still()[0], 0, "超时之后助手还能接下一个任务")

    def test_detached_child_is_cleaned_after_normal_exit(self):
        """Remotion 起的 Chromium 自成进程组，任务正常结束后也不能留下。"""
        (self.p / "fake_detached").write_text("1")
        code, out = self.still()
        self.assertEqual(code, 0, out)
        pid = int((self.p / "fake_detached.pid").read_text())
        with self.assertRaises(ProcessLookupError):
            os.kill(pid, 0)

    def test_cancel(self):
        (self.p / "fake_sleep").write_text("60")
        job = self.request("still", self.rel, "--comp", "C1", "--frame", "1", "--no-wait")[1].strip()
        time.sleep(1.0)
        self.assertEqual(self.request("cancel", job)[0], 0)
        code, out = self.request("wait", job)
        self.assertEqual(code, 130, out)

    def test_expired_request(self):
        job = "20250101-000000-cccccccc"
        path = Env.kit / ".render-helper/requests" / f".{job}.tmp"
        path.write_text(json.dumps({"v": 1, "id": job, "action": "studio-list"}))
        os.utime(path, (time.time() - 3600, time.time() - 3600))
        path.rename(path.with_name(f"{job}.json"))
        self.assertIn("作废", self.result_of(job)["reason"])


class NoHelper(unittest.TestCase):
    """另一个没有助手的仓库副本：请求方要报清楚、退出码 3、不留请求文件。"""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="render-request-test-")).resolve()
        (self.root / "tools").mkdir()
        shutil.copy2(KIT / "tools/render_request.py", self.root / "tools/render_request.py")

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def run_request(self, *args):
        r = sh(sys.executable, self.root / "tools/render_request.py", *args, cwd=self.root)
        return r.returncode, r.stdout + r.stderr

    def test_no_heartbeat(self):
        code, out = self.run_request("still", "projects/x", "--comp", "C1", "--frame", "1")
        self.assertEqual(code, 3, out)
        self.assertIn(f"cd {self.root} && python3 tools/render_helper.py", out)
        self.assertIn("没有心跳文件", out)
        self.assertFalse((self.root / ".render-helper/requests").exists())

    def test_stale_heartbeat(self):
        (self.root / ".render-helper/requests").mkdir(parents=True)
        (self.root / ".render-helper/heartbeat.json").write_text(json.dumps({"pid": 1, "time": time.time() - 120}))
        code, out = self.run_request("review", "projects/x", "C1-片:c1")
        self.assertEqual(code, 3, out)
        self.assertIn("心跳停在", out)
        self.assertIn("python3 tools/render_helper.py", out)
        self.assertEqual(list((self.root / ".render-helper/requests").iterdir()), [])
        self.assertEqual(self.run_request("status")[0], 3)

    def test_garbage_heartbeat(self):
        (self.root / ".render-helper").mkdir()
        (self.root / ".render-helper/heartbeat.json").write_text("{")
        self.assertEqual(self.run_request("status")[0], 3)

    def test_helper_dies_while_waiting(self):
        for sub in ("requests", "results", "logs"):
            (self.root / ".render-helper" / sub).mkdir(parents=True)
        (self.root / ".render-helper/heartbeat.json").write_text(json.dumps({"pid": 1, "time": time.time() - 13}))
        started = time.time()
        code, out = self.run_request("still", "projects/x", "--comp", "C1", "--frame", "1")
        self.assertEqual(code, 3, out)
        self.assertIn("心跳断了", out)
        self.assertLess(time.time() - started, 60)


class Loopback(unittest.TestCase):
    def test_servers_bind_loopback_only(self):
        script = ("const net=require('net');const out=[];let n=0;"
                  "for (const args of [[{port:0,host:'::'}],[{port:0,host:'0.0.0.0'}],[0],[0,'::'],[{port:0}]]) {"
                  "const s=net.createServer();s.listen(...args,()=>{out.push(s.address().address);s.close();if(++n===5)console.log(JSON.stringify(out));});}")
        r = sh("node", "-r", KIT / "tools/render_helper_loopback.cjs", "-e", script)
        self.assertEqual(r.returncode, 0, r.stderr)
        got = json.loads(r.stdout)
        self.assertEqual(len(got), 5)
        self.assertTrue(all(x in ("::1", "127.0.0.1") for x in got), got)


class NoGit(unittest.TestCase):
    def test_refuses_without_git_unless_trusted(self):
        root = Path(tempfile.mkdtemp(prefix="render-nogit-")).resolve()
        state = root.parent / (root.name + "-state")
        try:
            for rel in ("tools/render_helper.py", "tools/render_helper.lock.json", "tools/render_helper_loopback.cjs"):
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(KIT / rel, root / rel)
            (root / "skills/x/node_modules").mkdir(parents=True)
            (root / "skills/x/node_modules/skip.js").write_text("x")
            (root / "skills/x/a.sh").write_text("echo a\n")
            (root / "cases").mkdir()
            h = RH.Helper(root, state, auto_install=False, out=QUIET)
            h.kit.mkdir(parents=True)
            with self.assertRaises(SystemExit) as e:
                h.build_snapshot()
            self.assertIn("--trust-worktree", str(e.exception))
            h.trust_worktree = True
            h.build_snapshot()
            self.assertIn("skills/x/a.sh", h.manifest)
            self.assertNotIn("skills/x/node_modules/skip.js", h.manifest)
            self.assertIsNone(h.kit_problem())
            (root / "skills/x/a.sh").write_text("echo pwned\n")
            self.assertIn("skills/x/a.sh", h.kit_problem())
            self.assertEqual((h.snap / "skills/x/a.sh").read_text(), "echo a\n")
        finally:
            shutil.rmtree(root, ignore_errors=True)
            shutil.rmtree(state, ignore_errors=True)


def fake_python(path, version, base=None):
    """假解释器：只会回答 render_helper.python_info 的那一问。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"#!/bin/sh\necho {version}\necho {base or path}\n")
    path.chmod(0o755)
    return path


class PythonChoice(unittest.TestCase):
    """助手只用仓库外的 Python 3.10+；仓库里的 .venv 沙箱能改，不能用。"""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="render-py-")).resolve()
        self.root, self.bin = self.tmp / "kit", self.tmp / "bin"
        self.root.mkdir()
        self.saved = (os.environ["PATH"], RH.PY_DIRS)
        os.environ["PATH"], RH.PY_DIRS = str(self.bin), ()

    def tearDown(self):
        os.environ["PATH"], RH.PY_DIRS = self.saved
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_default_39_with_311_available(self):
        fake_python(self.bin / "python3", "3 9 6")
        want = fake_python(self.bin / "python3.11", "3 11 17")
        self.assertEqual(RH.find_python(self.root), str(want))

    def test_nothing_new_enough(self):
        fake_python(self.bin / "python3", "3 9 6")
        self.assertIsNone(RH.find_python(self.root))
        (self.bin / "python3.12").write_text("not executable")
        self.assertIsNone(RH.find_python(self.root))

    def test_newest_first_and_plain_python3_last(self):
        fake_python(self.bin / "python3", "3 12 2")
        self.assertEqual(RH.find_python(self.root), str(self.bin / "python3"))
        fake_python(self.bin / "python3.10", "3 10 9")
        fake_python(self.bin / "python3.13", "3 13 1")
        self.assertEqual(RH.find_python(self.root), str(self.bin / "python3.13"))

    def test_repo_venv_is_never_used(self):
        outside = fake_python(self.tmp / "opt/python3.11", "3 11 17")
        venv = fake_python(self.root / ".venv/bin/python3.12", "3 12 2", base=outside)
        os.environ["PATH"] = str(venv.parent)
        self.assertEqual(RH.find_python(self.root), str(outside), "仓库里的 .venv 要换成建它的那个解释器")
        fake_python(venv, "3 12 2", base=self.root / "copied/python3.12")
        fake_python(self.root / "copied/python3.12", "3 12 2")
        self.assertIsNone(RH.find_python(self.root), "解释器本身也在仓库里时不能用")
        link = self.bin / "python3.12"
        self.bin.mkdir()
        link.symlink_to(self.root / "copied/python3.12")
        os.environ["PATH"] = str(self.bin)
        self.assertIsNone(RH.find_python(self.root), "仓库外的符号链接指回仓库里也不行")

    def test_current_interpreter_check(self):
        self.assertIsNone(RH.python_problem(self.root))
        from unittest import mock
        with mock.patch.object(RH.sys, "version_info", (3, 9, 6, "final", 0)):
            self.assertIn("3.10", RH.python_problem(self.root))
        with mock.patch.object(RH.sys, "prefix", str(self.root / ".venv")):
            self.assertIn(".venv", RH.python_problem(self.root))
            h = RH.Helper(self.root, self.tmp / "state", auto_install=False, out=QUIET)
            with self.assertRaises(SystemExit):
                h.prepare_python()

    def test_helper_builds_its_own_env_outside_repo(self):
        os.environ["PATH"] = self.saved[0]
        deps = RH.PY_DEPS
        RH.PY_DEPS = ()         # 不联网：只建环境，不装包
        try:
            state = self.tmp / "state"
            h = RH.Helper(self.root, state, auto_install=False, out=QUIET)
            h.snap = self.tmp / "snap"
            self.assertFalse(h.prepare_python())
            self.assertEqual(h.py, sys.executable, "没装时退回启动助手的解释器")
            h.auto_install = True
            self.assertTrue(h.prepare_python())
            self.assertTrue(RH.inside(h.py, state / "python"), h.py)
            self.assertFalse(RH.inside(h.py, self.root))
            self.assertEqual(h.tool_path().split(":")[0], str(Path(h.py).parent))
            self.assertEqual(h.base_env(self.tmp)["RENDER_HELPER"], "1")
            r = sh(h.py, "-c", "import sys; print(sys.prefix != sys.base_prefix)")
            self.assertEqual(r.stdout.strip(), "True", r.stderr)
            mark = Path(h.pyenv) / "kept"
            mark.write_text("x")
            again = RH.Helper(self.root, state, auto_install=False, out=QUIET)
            again.snap = h.snap
            self.assertTrue(again.prepare_python(), "装过就直接用，不重装")
            self.assertTrue(mark.is_file())
        finally:
            RH.PY_DEPS = deps


class Restart(unittest.TestCase):
    def test_lost_job_reported_and_second_helper_refused(self):
        env = dict(os.environ, HOME=str(Env.tmp / "home"))
        r = sh(sys.executable, Env.kit / "tools/render_helper.py", "--state", Env.state, "--no-install", env=env)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("已经有一个渲染助手在运行", r.stdout + r.stderr)
        Env.stop()
        job = "20260101-000000-dddddddd"
        (Env.kit / ".render-helper/running" / f"{job}.json").write_text("{}")
        self.assertFalse((Env.kit / ".render-helper/heartbeat.json").exists(), "退出时应删掉心跳")
        Env.start()
        record = json.loads((Env.kit / ".render-helper/results" / f"{job}.json").read_text())
        self.assertEqual((record["state"], record["exit_code"]), ("lost", 75))


if __name__ == "__main__":
    unittest.main()
