"""Test the shipped Codex Skill entry, using disposable app evidence and stores."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

PACKAGE = Path(__file__).resolve().parents[1]
SESSION = "00000000-0000-0000-0000-000000000001"
PROJECT = "synthetic-project"


class CodexDeploymentV12(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.workspace = self.root / "workspace"
        self.workspace.mkdir()
        self.codex_home = self.root / "codex-home"
        (self.codex_home / "chat-services").mkdir(parents=True)
        self.skill = self.root / "installed-skill"
        shutil.copytree(PACKAGE / "skill", self.skill)
        self.runtime = PACKAGE / "common"
        (self.skill / "deployment.json").write_text(json.dumps({"format": 1, "runtime": str(self.runtime)}), encoding="utf-8")
        self.scope = self.root / "scope.json"
        self.scope.write_text(json.dumps({
            "threads": {"threads": [{"id": SESSION, "kind": "codex", "hostId": "local", "projectId": PROJECT}]},
            "projects": {"projects": [{"projectId": PROJECT, "projectKind": "local", "hostId": "local", "path": str(self.workspace)}]}
        }), encoding="utf-8")
        self.route_to(self.root / "source")

    def tearDown(self):
        self.temp.cleanup()

    def route_to(self, home):
        self.home = home
        (self.codex_home / "chat-services/projects.json").write_text(json.dumps({
            PROJECT: {"engine": "shared-memory-v1", "path": str(self.workspace),
                      "runtime": str(self.runtime), "memory": str(home)}
        }), encoding="utf-8")

    def call(self, *args, expected=0):
        proc = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8",
                               str(self.skill / "scripts/run_memory.py"),
                               "--scope-file", str(self.scope), "--workspace", str(self.workspace),
                               "--", *args],
                              env={**os.environ, "CODEX_HOME": str(self.codex_home), "CODEX_SESSION_ID": SESSION},
                              cwd=self.workspace, capture_output=True, timeout=30)
        self.assertEqual(proc.returncode, expected, proc.stdout)
        env = json.loads(proc.stdout)
        self.assertEqual(env["outcome"], "CONFIRMED", env)
        response = json.loads((Path(env["job_path"]) / env["files"]["response"]["path"]).read_bytes())
        return env, response

    def test_fresh_restore_and_binding_through_installed_skill(self):
        self.call("--op", "maintain", "--action", "init")
        title = self.root / "title.txt"
        body = self.root / "body.txt"
        title.write_text("復元のテスト", encoding="utf-8")
        body.write_text("共有補助記憶の本文", encoding="utf-8")
        _, saved = self.call("--op", "save", "--action", "create", "--request-id", "portable-restore",
                             "--kind", "fact", "--provenance", "user_stated", "--title-file", str(title),
                             "--body-file", str(body))
        source = self.home
        eid = saved["data"]["id"]
        _, backup = self.call("--op", "maintain", "--action", "backup")
        _, export = self.call("--op", "maintain", "--action", "export")
        for fmt, path in (("sqlite", backup["data"]["file"]), ("export", export["data"]["export_dir"])):
            with self.subTest(format=fmt):
                target = self.root / ("restored-" + fmt)
                self.route_to(target)
                _, imported = self.call("--op", "maintain", "--action", "import", "--format", fmt, "--input-path", path)
                self.assertFalse((target / "config.json").exists())
                sid = imported["data"]["stage_store_id"]
                bind = ("--op", "maintain", "--action", "bind", "--binding-store-id", sid,
                        "--binding-workspace-reference", str(self.workspace))
                _, denied = self.call(*bind, expected=1)
                self.assertEqual(denied["code"], "INVALID_PARAMS")
                self.assertFalse((target / "config.json").exists())
                accepted, _ = self.call(*bind, "--expected-old-store-id", "null")
                request = json.loads((Path(accepted["job_path"]) / "request.json").read_bytes())
                self.assertIsNone(request["params"]["expected_old_store_id"])
                before = (target / "config.json").read_bytes()
                _, conflict = self.call(*bind, "--expected-old-store-id", "null", expected=3)
                self.assertEqual(conflict["code"], "BINDING_CONFLICT")
                self.assertEqual((target / "config.json").read_bytes(), before)
                _, data = self.call("--op", "get", "--id", eid)
                self.assertEqual(data["data"]["record"]["body"], body.read_text(encoding="utf-8"))
                _, status = self.call("--op", "maintain", "--action", "status")
                self.assertEqual(status["store_id"], sid)
                self.assertEqual(status["data"]["schema_version"], 4)
        self.assertTrue((source / "config.json").exists())
