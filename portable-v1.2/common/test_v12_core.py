"""v1.2 frozen-design common-core acceptance regressions."""
from pathlib import Path
import json, sqlite3, tempfile, unittest, uuid, subprocess, sys
import memory_core as m

HOSTS=('codex','bionic','unsloth')
PID='v12-fixture-project'

class V12Core(unittest.TestCase):
    def setUp(self): self.tmp=tempfile.TemporaryDirectory(); self.home=Path(self.tmp.name)/'home'
    def tearDown(self): self.tmp.cleanup()
    def call(self,op,params,host='codex',home=None,expected=None):
        req={'api_version':1,'op':op,'context':{'host':host,'project_id':PID,'selection':'agent_asserted_host_verified'},'params':params}
        raw,exit_code=m.execute(m.canonical(req),str(home or self.home),expected)
        return json.loads(raw),exit_code
    def init(self,host='codex',home=None):
        return self.call('maintain',{'action':'init'},host,home)
    def test_new_schema4_for_all_hosts_and_unsloth(self):
        for host in HOSTS:
            home=Path(self.tmp.name)/host;result,code=self.init(host,home)
            self.assertEqual(code,0,result);sid=result['data']['store_id'];db=m.root_path(home,sid)/'memory.sqlite'
            c=sqlite3.connect(db);self.assertEqual(c.execute('PRAGMA user_version').fetchone()[0],4);self.assertEqual(c.execute('select schema_version,host_kind from store_meta').fetchone(),(4,host));c.close()
            saved,code=self.call('save',{'request_id':'s-'+host,'action':'create','record':{'title':'日本語','body':'共有記憶','kind':'fact','provenance':'user_stated'}},host,home,sid)
            self.assertEqual(code,0,saved)
    def test_expected_store_id_rejects_before_read_or_write(self):
        result,code=self.init();self.assertEqual(code,0);sid=result['data']['store_id'];db=m.root_path(self.home,sid)/'memory.sqlite';before=db.read_bytes()
        response,code=self.call('save',{'request_id':'must-not-write','action':'create','record':{'title':'no','body':'no','kind':'fact','provenance':'user_stated'}},expected='f'*32)
        self.assertEqual(response['code'],'BINDING_CONFLICT');self.assertEqual(code,m.EXIT['BINDING_CONFLICT']);self.assertEqual(db.read_bytes(),before)
        response,code=self.call('search',{'terms':['x']},expected='none');self.assertEqual(response['code'],'BINDING_CONFLICT')
    def test_schema3_codex_bionic_read_write_and_unsloth_rejected(self):
        sql=Path(__file__).with_name('fixtures-schema3.sql').read_text(encoding='utf-8')
        for host in ('codex','bionic'):
            home=Path(self.tmp.name)/('s3-'+host);sid=uuid.uuid4().hex;root=m.root_path(home,sid);root.mkdir(parents=True);db=root/'memory.sqlite'
            c=sqlite3.connect(db);c.executescript(sql);c.execute('INSERT INTO store_meta VALUES(1,3,?,?,?,?,0,0,?)',(sid,uuid.uuid4().hex,host,PID,'2026-12-21T00:00:00.000000Z'));c.commit();c.close()
            home.mkdir(parents=True,exist_ok=True);(home/'config.json').write_bytes(m.canonical({'schema':1,'bindings':[{'host':host,'project_id':PID,'store_id':sid,'workspace_reference':str(home)}]})+b'\n')
            status,code=self.call('maintain',{'action':'status'},host,home);self.assertEqual(code,0,status);self.assertEqual(status['data']['schema_version'],3)
            saved,code=self.call('save',{'request_id':'s3','action':'create','record':{'title':'v3','body':'kept schema','kind':'fact','provenance':'user_stated'}},host,home,sid);self.assertEqual(code,0,saved)
            if host=='codex':
                backup,code=self.call('maintain',{'action':'backup'},host,home);self.assertEqual(code,0,backup)
                target=Path(self.tmp.name)/'s3-import';staged,code=self.call('maintain',{'action':'import','format':'sqlite','input_path':backup['data']['file']},host,target);self.assertEqual(code,0,staged)
                imported=staged['data']['stage_store_id'];db2=m.root_path(target,imported)/'memory.sqlite';c2=sqlite3.connect(db2);self.assertEqual(c2.execute('PRAGMA user_version').fetchone()[0],3);c2.close()
                bind,code=self.call('maintain',{'action':'bind','binding':{'host':host,'project_id':PID,'store_id':imported,'workspace_reference':str(target)},'expected_old_store_id':None},host,target);self.assertEqual(code,0,bind)
        home=Path(self.tmp.name)/'s3-unsloth';sid=uuid.uuid4().hex;root=m.root_path(home,sid);root.mkdir(parents=True);db=root/'memory.sqlite';c=sqlite3.connect(db);c.executescript(sql);c.execute('INSERT INTO store_meta VALUES(1,3,?,?,?,?,0,0,?)',(sid,uuid.uuid4().hex,'codex',PID,'2026-12-21T00:00:00.000000Z'));c.commit();c.close();home.mkdir(parents=True,exist_ok=True);(home/'config.json').write_bytes(m.canonical({'schema':1,'bindings':[{'host':'unsloth','project_id':PID,'store_id':sid,'workspace_reference':str(home)}]})+b'\n')
        status,code=self.call('maintain',{'action':'status'},'unsloth',home);self.assertEqual(status['code'],'SCHEMA_UNSUPPORTED')
    def test_binding_switch_at_save_commit_rolls_back_transaction(self):
        initialized,code=self.init();self.assertEqual(code,0);sid=initialized['data']['store_id'];original=m.binding_commit_lock
        def switch_then_check(home,host,pid,store_id,deadline=None):
            cfg=m.config_read(home);cfg['bindings'][0]['store_id']='f'*32;m.atomic_config(home,cfg)
            return original(home,host,pid,store_id,deadline)
        from unittest.mock import patch
        with patch.object(m,'binding_commit_lock',side_effect=switch_then_check):
            rejected,code=self.call('save',{'request_id':'race-save','action':'create','record':{'title':'race','body':'must roll back','kind':'fact','provenance':'user_stated'}},expected=sid)
        self.assertEqual(rejected['code'],'BINDING_CONFLICT');self.assertEqual(code,m.EXIT['BINDING_CONFLICT'])
        c=sqlite3.connect(m.root_path(self.home,sid)/'memory.sqlite');self.assertEqual(c.execute('select count(*) from entries').fetchone()[0],0);self.assertEqual(c.execute('select count(*) from receipts').fetchone()[0],0);c.close()

    def test_legacy_v11_core_rejects_new_schema4_store(self):
        initialized,code=self.init();self.assertEqual(code,0);request={'api_version':1,'op':'maintain','context':{'host':'codex','project_id':PID,'selection':'agent_asserted_host_verified'},'params':{'action':'status'}}
        request_path=Path(self.tmp.name)/'old-core-request.json';request_path.write_bytes(m.canonical(request)+b'\n')
        old_core=Path(__file__).resolve().parents[1]/'tests'/'legacy-reference'/'memory_core.py'
        proc=subprocess.run([sys.executable,'-I','-B','-X','utf8',str(old_core),'--data-home',str(self.home),'--request-file',str(request_path)],capture_output=True,timeout=10)
        result=json.loads(proc.stdout);self.assertEqual(result['code'],'SCHEMA_UNSUPPORTED');self.assertEqual(proc.returncode,m.EXIT['SCHEMA_UNSUPPORTED'])

    def test_config_duplicate_scope_and_boolean_schema_rejected(self):
        self.home.mkdir(parents=True);binding={'host':'codex','project_id':PID,'store_id':'a'*32,'workspace_reference':'x'}
        for cfg in ({'schema':True,'bindings':[]},{'schema':1,'bindings':[binding,binding]}):
            (self.home/'config.json').write_bytes(m.canonical(cfg)+b'\n')
            result,code=self.call('maintain',{'action':'status'});self.assertEqual(result['code'],'INTEGRITY_FAILED');self.assertEqual(code,m.EXIT['INTEGRITY_FAILED'])
    def test_import_to_empty_home_then_explicit_cas_bind(self):
        source,code=self.init();self.assertEqual(code,0);sid=source['data']['store_id']
        saved,code=self.call('save',{'request_id':'src','action':'create','record':{'title':'portable','body':'snapshot','kind':'fact','provenance':'user_stated'}},expected=sid);self.assertEqual(code,0,saved)
        backup,code=self.call('maintain',{'action':'backup'});self.assertEqual(code,0,backup)
        target=Path(self.tmp.name)/'empty'
        corrupt=Path(self.tmp.name)/'corrupt';corrupt.mkdir();(corrupt/'config.json').write_bytes(b'{bad')
        denied,code=self.call('maintain',{'action':'import','format':'sqlite','input_path':backup['data']['file']},home=corrupt);self.assertEqual(denied['code'],'INTEGRITY_FAILED');self.assertFalse((corrupt/'stores').exists())
        staged,code=self.call('maintain',{'action':'import','format':'sqlite','input_path':backup['data']['file']},home=target)
        self.assertEqual(code,0,staged);stage_id=staged['data']['stage_store_id'];self.assertFalse((target/'config.json').exists())
        bind,code=self.call('maintain',{'action':'bind','binding':{'host':'codex','project_id':PID,'store_id':stage_id,'workspace_reference':str(target)},'expected_old_store_id':None},home=target)
        self.assertEqual(code,0,bind)
        got,code=self.call('search',{'terms':['snapshot']},home=target);self.assertEqual(code,0,got);self.assertEqual(got['data']['returned_count'],1)
    def test_bind_requires_explicit_cas_and_rejects_incomplete_or_logically_bad_candidate(self):
        source,code=self.init();old=source['data']['store_id'];candidate_home=Path(self.tmp.name)/'candidate';candidate,code=self.init(home=candidate_home);sid=candidate['data']['store_id']
        cfg=m.config_read(candidate_home);cfg['bindings']=[];m.atomic_config(candidate_home,cfg)
        missing,code=self.call('maintain',{'action':'bind','binding':{'host':'codex','project_id':PID,'store_id':sid,'workspace_reference':'x'}},home=candidate_home)
        self.assertEqual(missing['code'],'INVALID_PARAMS');self.assertEqual(m.config_read(candidate_home)['bindings'],[])
        db=m.root_path(candidate_home,sid)/'memory.sqlite';c=sqlite3.connect(db);c.execute('DROP TRIGGER versions_no_delete');c.commit();c.close()
        bad,code=self.call('maintain',{'action':'bind','binding':{'host':'codex','project_id':PID,'store_id':sid,'workspace_reference':'x'},'expected_old_store_id':None},home=candidate_home)
        self.assertEqual(bad['code'],'INTEGRITY_FAILED');self.assertEqual(m.config_read(candidate_home)['bindings'],[])
        self.assertEqual(m.config_read(self.home)['bindings'][0]['store_id'],old)

    def test_backup_rejects_sqlite_integrity_ok_but_logically_tampered_snapshot(self):
        init,code=self.init();sid=init['data']['store_id'];saved,code=self.call('save',{'request_id':'tamper','action':'create','record':{'title':'hash','body':'original','kind':'fact','provenance':'user_stated'}});self.assertEqual(code,0,saved)
        db=m.root_path(self.home,sid)/'memory.sqlite';c=sqlite3.connect(db);c.execute('DROP TRIGGER versions_no_update');c.execute("UPDATE versions SET body='altered' WHERE entry_id=?",(saved['data']['id'],));c.commit();c.close()
        result,code=self.call('maintain',{'action':'backup'});self.assertEqual(result['code'],'INTEGRITY_FAILED');self.assertNotEqual(code,0)
        backup_dir=m.root_path(self.home,sid)/'backups';self.assertFalse(list(backup_dir.glob('*.manifest.json')) if backup_dir.exists() else False)
    def test_body_paging_escapes_fit_budget(self):
        init,code=self.init();sid=init['data']['store_id'];body='\x01'*1000
        saved,code=self.call('save',{'request_id':'controls','action':'create','record':{'title':'controls','body':body,'kind':'fact','provenance':'user_stated'}});self.assertEqual(code,0,saved)
        page,code=self.call('get',{'id':saved['data']['id'],'part':'body','budget_bytes':2048});self.assertEqual(code,0,page);self.assertLessEqual(len(m.response_bytes(page)),2048)
        pieces=[page['data']['record']['body']];cursor=page['next']
        while cursor:
            page,code=self.call('get',{'cursor':cursor,'budget_bytes':2048});self.assertEqual(code,0,page);pieces.append(page['data']['record']['body']);cursor=page['next']
        self.assertEqual(''.join(pieces),body)

if __name__=='__main__':unittest.main(verbosity=2)
