"""Independent probes for the frozen v1.2 acceptance contracts."""
import json
import os
import shutil
import subprocess
import sys
import sqlite3
import tempfile
import unittest
import uuid
import threading
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import memory_core as m
import adapter_common as a
from test_v12_core import PID
import test_adapter_recovery


class CoreAudit(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.home = self.root / "data"

    def tearDown(self):
        self.temp.cleanup()

    def call(self, op, params, home=None, host="codex"):
        req = {"api_version": 1, "op": op, "context": {"host": host, "project_id": PID, "selection": "agent_asserted_host_verified"}, "params": params}
        raw, rc = m.execute(m.canonical(req), str(home or self.home))
        result = json.loads(raw)
        self.assertEqual(len(raw), result["response_bytes"])
        return result, rc

    def init(self):
        result, rc = self.call("maintain", {"action": "init"})
        self.assertEqual(rc, 0, result)
        return result["data"]["store_id"]

    def create(self, rid="create"):
        result, rc = self.call("save", {"request_id": rid, "action": "create", "record": {"title": "test", "body": "audit body", "kind": "fact", "provenance": "user_stated"}})
        self.assertEqual(rc, 0, result)
        return result["data"]

    def test_unknown_init_params_and_bad_workspace_are_rejected_without_binding(self):
        for params in ({"action":"init","unknown":True}, {"action":"init","workspace_reference":123}):
            result, rc = self.call("maintain", params)
            self.assertEqual(result["code"], "INVALID_PARAMS", result)
            self.assertFalse((self.home / "config.json").exists())

    def test_bootstrap_unknown_params_rejected(self):
        self.init()
        result, rc = self.call("bootstrap", {"unknown":True})
        self.assertEqual(result["code"], "INVALID_PARAMS", result)

    def test_update_requires_change_and_accepts_content_hash_guard(self):
        sid = self.init()
        data = self.create()
        base = {"request_id":"update","action":"update","id":data["id"],"expected_revision":1}
        result, rc = self.call("save", base)
        self.assertEqual(result["code"],"INVALID_PARAMS",result)
        db = m.root_path(self.home,sid)/"memory.sqlite"
        with closing(sqlite3.connect(db)) as c:
            content = c.execute("SELECT content_sha256 FROM versions").fetchone()[0]
        result, rc = self.call("save", {**base,"set":{"title":"new"},"expected_content_sha256":content})
        self.assertEqual(rc,0,result)

    def test_clock_rollback_warning(self):
        self.init()
        with patch.object(m,"utcnow",return_value="2030-01-01T00:00:00.000000Z"):
            data = self.create()
        with patch.object(m,"utcnow",return_value="2029-01-01T00:00:00.000000Z"):
            response, rc = self.call("save",{"request_id":"clock","action":"update","id":data["id"],"expected_revision":1,"set":{"title":"new"}})
        self.assertEqual(rc,0,response)
        self.assertIn("CLOCK_ROLLBACK",[x["code"] for x in response["warnings"]])

    def test_import_returns_real_stage_generation(self):
        sid = self.init()
        self.create("one")
        self.create("two")
        backup, rc = self.call("maintain",{"action":"backup"})
        self.assertEqual(rc,0,backup)
        target = self.root/"restore"
        result, rc = self.call("maintain",{"action":"import","format":"sqlite","input_path":backup["data"]["file"]},target)
        self.assertEqual(rc,0,result)
        with closing(sqlite3.connect(m.root_path(target,result["data"]["stage_store_id"])/"memory.sqlite")) as c:
            gen = c.execute("SELECT generation FROM store_meta").fetchone()[0]
        self.assertEqual(result["generation"],gen)
        self.assertEqual(gen,backup["data"]["generation"]+1)

    def test_bind_closes_candidate_read_transaction_before_config_lock(self):
        sid = self.init()
        connection = None
        original_connect, original_lock = m.connect,m.acquire_lock
        def connect(*args,**kwargs):
            nonlocal connection
            connection = original_connect(*args,**kwargs)
            return connection
        def lock(*args,**kwargs):
            with self.assertRaises(sqlite3.ProgrammingError):
                connection.execute("SELECT 1")
            return original_lock(*args,**kwargs)
        with patch.object(m,"connect",side_effect=connect),patch.object(m,"acquire_lock",side_effect=lock):
            result, rc = self.call("maintain",{"action":"bind","binding":{"host":"codex","project_id":PID,"store_id":sid,"workspace_reference":"moved"},"expected_old_store_id":sid})
        self.assertEqual(rc,0,result)

    def test_bind_invalid_workspace_cannot_corrupt_config(self):
        sid = self.init()
        before = (self.home/"config.json").read_bytes()
        result, rc = self.call("maintain",{"action":"bind","binding":{"host":"codex","project_id":PID,"store_id":sid,"workspace_reference":42},"expected_old_store_id":sid})
        self.assertEqual(result["code"],"INVALID_PARAMS",result)
        self.assertEqual((self.home/"config.json").read_bytes(),before)

    def test_schema_check_literal_change_is_detected(self):
        sid=self.init()
        db=m.root_path(self.home,sid)/"memory.sqlite"
        with closing(sqlite3.connect(db)) as c:
            c.execute("PRAGMA writable_schema=ON")
            sql=c.execute("SELECT sql FROM sqlite_master WHERE name='versions'").fetchone()[0]
            changed=sql.replace("'active'","'ACTIVE'")
            self.assertNotEqual(sql,changed)
            c.execute("UPDATE sqlite_master SET sql=? WHERE name='versions'",(changed,))
            c.commit()
        result,rc=self.call("maintain",{"action":"validate"})
        self.assertEqual(result["code"],"INTEGRITY_FAILED",result)

    def test_binding_save_real_candidate_both_commit_orders(self):
        sid=self.init()
        backup,rc=self.call("maintain",{"action":"backup"})
        self.assertEqual(rc,0,backup)
        staged,rc=self.call("maintain",{"action":"import","format":"sqlite","input_path":backup["data"]["file"]})
        self.assertEqual(rc,0,staged)
        other=staged["data"]["stage_store_id"]
        def bind(target,expected):
            return self.call("maintain",{"action":"bind","binding":{"host":"codex","project_id":PID,"store_id":target,"workspace_reference":str(self.home)},"expected_old_store_id":expected})
        reached=threading.Event();release=threading.Event();results=[]
        original=m.binding_commit_lock
        def gated(*args,**kwargs):
            reached.set()
            if not release.wait(5):raise RuntimeError("test synchronization timeout")
            return original(*args,**kwargs)
        request={"request_id":"race","action":"create","record":{"title":"pending","body":"old store","kind":"fact","provenance":"user_stated"}}
        with patch.object(m,"binding_commit_lock",side_effect=gated):
            worker=threading.Thread(target=lambda:results.append(self.call("save",request)),daemon=True)
            worker.start()
            try:
                self.assertTrue(reached.wait(5))
                result,rc=bind(other,sid)
                self.assertEqual(rc,0,result)
            finally:
                release.set();worker.join(8)
            self.assertFalse(worker.is_alive())
        self.assertEqual(results[0][0]["code"],"BINDING_CONFLICT")
        with closing(sqlite3.connect(m.root_path(self.home,sid)/"memory.sqlite")) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM entries").fetchone()[0],0)
        result,rc=bind(sid,other)
        self.assertEqual(rc,0,result)
        saved,rc=self.call("save",request)
        self.assertEqual(rc,0,saved)
        result,rc=bind(other,sid)
        self.assertEqual(rc,0,result)
        with closing(sqlite3.connect(m.root_path(self.home,sid)/"memory.sqlite")) as old,closing(sqlite3.connect(m.root_path(self.home,other)/"memory.sqlite")) as new:
            self.assertEqual(old.execute("SELECT count(*) FROM receipts").fetchone()[0],1)
            self.assertEqual(new.execute("SELECT count(*) FROM receipts").fetchone()[0],0)

    def test_export_rejects_unknown_file_even_if_manifest_lists_it(self):
        self.init()
        exported, rc = self.call("maintain",{"action":"export"})
        self.assertEqual(rc,0,exported)
        root = Path(exported["data"]["export_dir"])
        extra = root/"extra.txt"
        extra.write_bytes(b"unknown")
        manifest = root/"MANIFEST.json"
        obj = json.loads(manifest.read_bytes())
        obj["files"]["extra.txt"]={"size_bytes":7,"sha256":m.digest(b"unknown")}
        manifest.write_bytes(m.canonical(obj)+b"\n")
        result, rc = self.call("maintain",{"action":"import","format":"export","input_path":str(root)},self.root/"restore")
        self.assertEqual(result["code"],"INTEGRITY_FAILED",result)

    def test_export_rejects_jsonl_mismatch_even_with_matching_hash(self):
        self.init()
        self.create()
        exported, rc = self.call("maintain",{"action":"export"})
        self.assertEqual(rc,0,exported)
        root = Path(exported["data"]["export_dir"])
        path = root/"versions.jsonl"
        raw = path.read_bytes().replace(b"audit body",b"altered body")
        self.assertIn(b"altered body",raw)
        path.write_bytes(raw)
        manifest = root/"MANIFEST.json"
        obj = json.loads(manifest.read_bytes())
        obj["files"]["versions.jsonl"].update(size_bytes=len(raw),sha256=m.digest(raw))
        manifest.write_bytes(m.canonical(obj)+b"\n")
        result, rc = self.call("maintain",{"action":"import","format":"export","input_path":str(root)},self.root/"restore")
        self.assertEqual(result["code"],"INTEGRITY_FAILED",result)

    def test_full_schema_host_compatibility_matrix(self):
        for version,hosts in ((3,("codex","bionic")),(4,("codex","bionic","unsloth"))):
            for host in hosts:
                with self.subTest(version=version,host=host):
                    home=self.root/f"{version}-{host}"
                    if version==3:
                        sid=uuid.uuid4().hex
                        db=m.root_path(home,sid)/"memory.sqlite"
                        db.parent.mkdir(parents=True)
                        with closing(sqlite3.connect(db)) as conn:
                            conn.executescript(Path(__file__).with_name("fixtures-schema3.sql").read_text(encoding="utf-8"))
                            conn.execute("INSERT INTO store_meta VALUES(1,3,?,?,?,?,0,0,?)",(sid,uuid.uuid4().hex,host,PID,m.utcnow()))
                            conn.commit()
                        m.atomic_config(home,{"schema":1,"bindings":[{"host":host,"project_id":PID,"store_id":sid,"workspace_reference":str(home)}]})
                    def call(op,params,where=home):
                        result,rc=self.call(op,params,where,host)
                        self.assertEqual(rc,0,result)
                        return result
                    if version==4: sid=call("maintain",{"action":"init"})["data"]["store_id"]
                    call("bootstrap",{})
                    record={"request_id":"new","action":"create","record":{"title":"schema matrix","body":"first","kind":"fact","provenance":"user_stated"}}
                    created=call("save",record)["data"]
                    self.assertTrue(call("save",record)["data"]["replayed"])
                    eid=created["id"]
                    call("save",{"request_id":"edit","action":"update","id":eid,"expected_revision":1,"set":{"title":"schema matrix updated"}})
                    self.assertEqual(call("search",{"terms":["matrix"]})["data"]["returned_count"],1)
                    self.assertEqual(call("get",{"id":eid,"revision":1})["data"]["record"]["body"],"first")
                    status=call("maintain",{"action":"status"})["data"]
                    self.assertEqual(status["schema_version"],version)
                    self.assertTrue(call("maintain",{"action":"validate"})["data"]["valid"])
                    generation=call("maintain",{"action":"reindex"})["generation"]
                    self.assertEqual(generation,status["generation"]+1)
                    backup=call("maintain",{"action":"backup"})["data"]["file"]
                    exported=call("maintain",{"action":"export"})["data"]["export_dir"]
                    for fmt,path in (("sqlite",backup),("export",exported)):
                        target=self.root/f"{version}-{host}-{fmt}"
                        staged=call("maintain",{"action":"import","format":fmt,"input_path":path},target)
                        new=staged["data"]["stage_store_id"]
                        self.assertNotEqual(sid,new)
                        self.assertEqual(staged["generation"],generation+1)
                        self.assertFalse((target/"config.json").exists())
                        call("maintain",{"action":"bind","binding":{"host":host,"project_id":PID,"store_id":new,"workspace_reference":str(target)},"expected_old_store_id":None},target)
                        self.assertTrue(call("maintain",{"action":"validate"},target)["data"]["valid"])
                        self.assertEqual(call("maintain",{"action":"status"},target)["data"]["schema_version"],version)
                        with closing(sqlite3.connect(m.root_path(home,sid)/"memory.sqlite")) as src, closing(sqlite3.connect(m.root_path(target,new)/"memory.sqlite")) as dst:
                            for table in ("entries","versions","receipts","legacy_sources"):
                                self.assertEqual(src.execute("SELECT * FROM "+table+" ORDER BY 1").fetchall(),dst.execute("SELECT * FROM "+table+" ORDER BY 1").fetchall(),table)
                            self.assertNotEqual(src.execute("SELECT incarnation_id FROM store_meta").fetchone(),dst.execute("SELECT incarnation_id FROM store_meta").fetchone())

    def test_actual_onedrive_code_data_job_export_restore(self):
        configured=os.environ.get("OneDrive")
        if not configured or not Path(configured).is_dir():
            self.skipTest("OneDrive location unavailable")
        with tempfile.TemporaryDirectory(prefix=".auxmem-v12-test-",dir=configured) as temp:
            root=Path(temp)
            runtime=root/"code";runtime.mkdir()
            for name in ("memory_core.py","schema.sql","code-status-exit-contract.json","adapter_common.py","codex_adapter.py","unsloth_adapter.py"):
                shutil.copyfile(Path(__file__).with_name(name),runtime/name)
            home=root/"データ #";jobs=root/"jobs";export=root/"exports"
            def invoke(*args):
                proc=subprocess.run([sys.executable,"-I","-B","-X","utf8",str(runtime/"unsloth_adapter.py"),"--data-home",str(home),"--project-id",PID,"--job-parent",str(jobs),*args],capture_output=True,timeout=30)
                result=json.loads(proc.stdout)
                self.assertEqual(proc.returncode,0,result)
                return result,json.loads((Path(result["job_path"])/result["files"]["response"]["path"]).read_bytes())
            invoke("--op","maintain","--action","init")
            title=root/"title.txt";title.write_text("isolated test",encoding="utf-8")
            source=root/"body.txt";source.write_text("新規の試験データ",encoding="utf-8")
            env,value=invoke("--op","save","--action","create","--request-id","onedrive-fixture","--kind","fact","--provenance","user_stated","--title-file",str(title),"--body-file",str(source))
            invoke("--retry-job",env["job_id"])
            _,found=invoke("--op","get","--id",value["data"]["id"])
            self.assertEqual(found["data"]["record"]["body"],source.read_text(encoding="utf-8"))
            _,result=invoke("--op","maintain","--action","export","--output-parent",str(export))
            imported,rc=self.call("maintain",{"action":"import","format":"export","input_path":result["data"]["export_dir"]},root/"restore","unsloth")
            self.assertEqual(rc,0,imported)
            self.assertTrue(Path(imported["data"]["stage_root"]).is_dir())


class AdapterAudit(unittest.TestCase):
    # Reuse the subprocess fixture without inheriting its existing test cases.
    setUp = test_adapter_recovery.AdapterRecoveryTests.setUp
    tearDown = test_adapter_recovery.AdapterRecoveryTests.tearDown
    call = test_adapter_recovery.AdapterRecoveryTests.call
    init = test_adapter_recovery.AdapterRecoveryTests.init
    save = test_adapter_recovery.AdapterRecoveryTests.save
    response = test_adapter_recovery.AdapterRecoveryTests.response

    def test_legacy_next_uses_original_verified_store(self):
        self.init("codex")
        job, _ = self.save("codex")
        eid = json.loads((job/"response.json").read_bytes())["data"]["id"]
        page, rc = self.call("codex","--op","get","--id",eid,"--budget-bytes","2048")
        self.assertEqual(rc,0,page)
        self.assertTrue(page["has_more"])
        (Path(page["job_path"])/"target.json").unlink()
        result, rc = self.call("codex","--next-from-job",page["job_id"])
        self.assertEqual(rc,0,result)

    def test_legacy_bound_view_refuses_binding_change(self):
        self.init("codex")
        job, ident = self.save("codex")
        (job/"target.json").unlink()
        config = self.root/"codex"/"data"/"config.json"
        cfg = json.loads(config.read_bytes())
        cfg["bindings"][0]["store_id"]="f"*32
        config.write_bytes(m.canonical(cfg)+b"\n")
        result, rc = self.call("codex","--view-job",ident)
        self.assertEqual(result["outcome"],"NOT_RUN", result)
        self.assertEqual(result.get("reason_code"),"BINDING_CONFLICT")

    def test_target_and_response_store_mismatch_refused(self):
        self.init("codex")
        job, ident = self.save("codex")
        path = job/"target.json"
        target = json.loads(path.read_bytes())
        target["store_id"]="f"*32
        path.write_bytes(m.canonical(target)+b"\n")
        result, rc = self.call("codex","--retry-job",ident)
        self.assertEqual(result["outcome"],"NOT_RUN",result)

    def test_uncertain_core_outcome_not_confirmed(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            job = root/("a"*16)
            job.mkdir()
            value = {"api_version":1,"op":"save","status":"ERROR","code":"OUTCOME_UNCERTAIN","store_id":None,"generation":None,"data":None,"warnings":[],"next":None,"response_bytes":0}
            raw = m.response_bytes(value)
            p = job/"response.json"
            p.write_bytes(raw)
            env = a.envelope("OUTCOME_UNCERTAIN","ERROR","save",m.EXIT["OUTCOME_UNCERTAIN"],job.name,p,raw,root)
            self.assertEqual(env["outcome"],"UNKNOWN")

