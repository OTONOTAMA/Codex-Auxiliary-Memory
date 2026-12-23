"""Exercise import and explicit binding CAS through the three public CLI shims."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HOSTS = ("codex", "bionic", "unsloth")
PROJECT = "bind-cas-audit"


class BindCasAdapterTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def call(self, host, home, *args, project=PROJECT):
        launcher = Path(__file__).with_name(host + "_adapter.py")
        proc = subprocess.run(
            [sys.executable, "-I", "-B", "-X", "utf8", str(launcher),
             "--data-home", str(home), "--project-id", project,
             "--job-parent", str(self.root / host / "jobs"), *args],
            capture_output=True, timeout=30)
        self.assertEqual(proc.stdout.count(b"\n"), 1, proc.stdout)
        env = json.loads(proc.stdout)
        job = Path(env["job_path"])
        request = (job / "request.json").read_bytes()
        self.assertEqual((job / "request.sha256").read_text(encoding="ascii").strip(),
                         hashlib.sha256(request).hexdigest())
        response_info = env["files"]["response"]
        response = (job / response_info["path"]).read_bytes()
        self.assertEqual(response_info["sha256"], hashlib.sha256(response).hexdigest())
        self.assertEqual(response_info["size_bytes"], len(response))
        value = json.loads(response)
        self.assertEqual(value["response_bytes"], len(response))
        self.assertEqual(env["core_exit"], proc.returncode)
        self.assertEqual(env["outcome"], "CONFIRMED")
        return proc.returncode, value, json.loads(request)

    def fixture(self, host):
        home = self.root / host / "source"
        rc, value, _ = self.call(host, home, "--op", "maintain", "--action", "init")
        self.assertEqual(rc, 0, value)
        title = self.root / host / "title.txt"
        body = title.with_name("body.txt")
        title.write_text("復元試験", encoding="utf-8")
        body.write_text("本文の同一性確認", encoding="utf-8")
        rc, value, _ = self.call(host, home, "--op", "save", "--action", "create",
                                  "--request-id", "restore-fixture", "--kind", "fact",
                                  "--provenance", "user_stated", "--title-file", str(title),
                                  "--body-file", str(body))
        self.assertEqual(rc, 0, value)
        eid = value["data"]["id"]
        outputs = {}
        for action, fmt, key in (("backup", "sqlite", "file"), ("export", "export", "export_dir")):
            rc, result, _ = self.call(host, home, "--op", "maintain", "--action", action)
            self.assertEqual(rc, 0, result)
            outputs[fmt] = result["data"][key]
        return eid, outputs

    def stage(self, host, home, fmt, source):
        rc, result, _ = self.call(host, home, "--op", "maintain", "--action", "import",
                                  "--format", fmt, "--input-path", source)
        self.assertEqual(rc, 0, result)
        self.assertFalse(result["data"]["binding_changed"])
        return result["data"]["stage_store_id"]

    def bind(self, host, home, sid, *expected):
        return self.call(host, home, "--op", "maintain", "--action", "bind",
                         "--binding-store-id", sid, "--binding-workspace-reference", str(home),
                         *expected)

    def test_explicit_null_restores_both_formats_on_all_hosts(self):
        for host in HOSTS:
            eid, outputs = self.fixture(host)
            for fmt, source in outputs.items():
                with self.subTest(host=host, format=fmt):
                    target = self.root / host / ("fresh-" + fmt)
                    sid = self.stage(host, target, fmt, source)
                    self.assertFalse((target / "config.json").exists())
                    args = ("--expected-old-store-id", "null") if fmt == "sqlite" else ("--expected-old-store-id=null",)
                    rc, result, request = self.bind(host, target, sid, *args)
                    self.assertEqual(rc, 0, result)
                    self.assertIn("expected_old_store_id", request["params"])
                    self.assertIsNone(request["params"]["expected_old_store_id"])
                    self.assertIsNone(result["data"]["previous_store_id"])
                    rc, status, _ = self.call(host, target, "--op", "maintain", "--action", "status")
                    self.assertEqual(rc, 0, status)
                    self.assertEqual(status["store_id"], sid)
                    self.assertEqual(status["data"]["schema_version"], 4)
                    rc, get, _ = self.call(host, target, "--op", "get", "--id", eid)
                    self.assertEqual(rc, 0, get)
                    self.assertEqual(get["data"]["record"]["body"], "本文の同一性確認")
                    rc, validate, _ = self.call(host, target, "--op", "maintain", "--action", "validate")
                    self.assertEqual(rc, 0, validate)
                    self.assertTrue(validate["data"]["valid"])

    def test_omission_and_malformed_values_cannot_bind(self):
        for host in HOSTS:
            _, outputs = self.fixture(host)
            home = self.root / host / "reject"
            sid = self.stage(host, home, "sqlite", outputs["sqlite"])
            db = home / "stores" / sid / "memory.sqlite"
            before = db.read_bytes()
            for args in ((), ("--expected-old-store-id", "NULL"),
                         ("--expected-old-store-id", "none"),
                         ("--expected-old-store-id", ""),
                         ("--expected-old-store-id", "true"),
                         ("--expected-old-store-id", "a" * 31),
                         ("--expected-old-store-id", "a" * 33),
                         ("--expected-old-store-id", "f" * 32)):
                with self.subTest(host=host, args=args):
                    rc, value, req = self.bind(host, home, sid, *args)
                    code = "BINDING_CONFLICT" if args and args[-1] == "f" * 32 else "INVALID_PARAMS"
                    self.assertEqual(value["code"], code, value)
                    self.assertNotEqual(rc, 0)
                    if not args:
                        self.assertNotIn("expected_old_store_id", req["params"])
                    self.assertFalse((home / "config.json").exists())
                    self.assertEqual(db.read_bytes(), before)

    def test_null_is_scope_local_and_cannot_replace_existing_binding(self):
        for host in HOSTS:
            _, outputs = self.fixture(host)
            home = self.root / host / "existing-config"
            # Existing registration for a different project must be preserved.
            rc, other, _ = self.call(host, home, "--op", "maintain", "--action", "init", project="other-project")
            self.assertEqual(rc, 0, other)
            other_sid = other["data"]["store_id"]
            sid = self.stage(host, home, "sqlite", outputs["sqlite"])
            rc, value, _ = self.bind(host, home, sid, "--expected-old-store-id", "null")
            self.assertEqual(rc, 0, value)
            next_sid = self.stage(host, home, "export", outputs["export"])
            config_file = home / "config.json"
            before = config_file.read_bytes()
            for expected in ("null", "f" * 32):
                rc, value, _ = self.bind(host, home, next_sid, "--expected-old-store-id", expected)
                self.assertEqual(value["code"], "BINDING_CONFLICT", value)
                self.assertEqual(config_file.read_bytes(), before)
            rc, value, req = self.bind(host, home, next_sid, "--expected-old-store-id", sid)
            self.assertEqual(rc, 0, value)
            self.assertEqual(req["params"]["expected_old_store_id"], sid)
            self.assertEqual(value["data"]["previous_store_id"], sid)
            cfg = json.loads(config_file.read_bytes())
            self.assertEqual({b["project_id"]: b["store_id"] for b in cfg["bindings"]},
                             {PROJECT: next_sid, "other-project": other_sid})

