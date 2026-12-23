#!/usr/bin/env python3
"""Codex adapter launcher. Caller must verify current session/project in Codex first."""
import argparse,secrets,sys,json,re,os
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from adapter_common import CONTRACT,build_request,write_new,invoke,envelope,pairs,parse_saved_response,view_text,utf8_range,digest,canonical,operation_timeout
from memory_core import MAX_REQUEST,contained_path,config_path,config_read,binding_for


def current_store_id(data_home,host,project_id):
    path=config_path(data_home)
    if not path.is_file():return None
    cfg=config_read(data_home)
    try:return binding_for(cfg,host,project_id)["store_id"]
    except Exception as exc:
        if getattr(exc,"code",None)=="BINDING_MISSING":return None
        raise

def target_path(root):return contained_path(root/"target.json",root)
def save_target(root,host,project_id,store_id,request_hash):
    value={"format":1,"host":host,"project_id":project_id,"store_id":store_id,"request_sha256":request_hash}
    path=target_path(root)
    with open(path,"xb") as f:f.write(canonical(value)+b"\n");f.flush();os.fsync(f.fileno())
    return value
def read_target(root,host,project_id,request_hash=None):
    path=target_path(root)
    if not path.is_file():return None
    value=json.loads(path.read_bytes().decode("utf-8","strict"),object_pairs_hook=pairs,parse_constant=lambda _:(_ for _ in ()).throw(ValueError("invalid number")))
    if type(value)is not dict or set(value)!={"format","host","project_id","store_id","request_sha256"} or type(value["format"])is not int or value["format"]!=1 or value["host"]!=host or value["project_id"]!=project_id or (value["store_id"] is not None and (type(value["store_id"])is not str or not re.fullmatch(r"[0-9a-f]{32}",value["store_id"]))) or not re.fullmatch(r"[0-9a-f]{64}",value["request_sha256"]):raise ValueError("target record invalid")
    if request_hash is not None and value["request_sha256"]!=request_hash:raise ValueError("target/request hash mismatch")
    return value

def is_unbound_request(request):
    params=request.get("params",{});action=params.get("action") if request.get("op")=="maintain" else None
    return action in ("init","import","bind") or (action=="migrate" and (params.get("phase")=="stage" or "target_store_id" in params))

def saved_job(parent,job,host,project_id,allow_missing_transport=False):
    if not re.fullmatch(r'[0-9a-f]{16}',job):raise ValueError('invalid job ID')
    root=contained_path(parent/job,parent);request=root/'request.json';response=root/'response.json';adapter=root/'adapter.json'
    checksum=root/'request.sha256'
    for path in (request,response,adapter,checksum):contained_path(path,root)
    if not request.is_file() or request.stat().st_size>MAX_REQUEST:raise ValueError('saved request missing or unsafe')
    request_raw=request.read_bytes()
    pinned=checksum.is_file()
    if pinned and checksum.read_bytes()!=(digest(request_raw)+'\n').encode('ascii'):raise ValueError('saved request hash mismatch')
    saved=json.loads(request_raw.decode('utf-8','strict'),object_pairs_hook=pairs,parse_constant=lambda _:(_ for _ in ()).throw(ValueError('invalid number')))
    context=saved.get('context') if type(saved)is dict else None
    if type(saved)is not dict or saved.get('api_version')!=1 or type(context)is not dict or context.get('host')!=host or context.get('project_id')!=project_id:raise ValueError('saved request scope mismatch')
    if allow_missing_transport and (not response.is_file() or not adapter.is_file()):
        if not pinned:raise ValueError('unconfirmed legacy job has no pinned request')
        if saved.get('op')!='save':raise ValueError('request-only recovery is limited to save')
        return root,request,response,saved,None,None,None
    result,raw=parse_saved_response(response)
    if result.get('op')!=saved.get('op'):raise ValueError('saved request/response operation mismatch')
    recorded=json.loads(adapter.read_bytes().decode('utf-8','strict'),object_pairs_hook=pairs) if adapter.is_file() else None
    if type(recorded)is not dict or recorded.get('job_id')!=job or recorded.get('op')!=result['op'] or recorded.get('status')!=result['status'] or recorded.get('code')!=result['code']:raise ValueError('saved adapter envelope mismatch')
    response_ref=recorded.get('files',{}).get('response',{})
    if response_ref.get('path')!='response.json' or response_ref.get('size_bytes')!=len(raw) or response_ref.get('sha256')!=digest(raw):raise ValueError('saved response hash mismatch')
    return root,request,response,saved,result,raw,recorded

def save_adapter_record(response_path,env):
    path=Path(response_path).with_name('adapter.json');raw=canonical(env)+b'\n'
    with open(path,'xb') as stream:stream.write(raw);stream.flush();os.fsync(stream.fileno())

def main(host='codex'):
    ap=argparse.ArgumentParser();ap.add_argument('--data-home',required=True);ap.add_argument('--project-id',required=True);ap.add_argument('--job-parent',required=True);ap.add_argument('--op',choices=['bootstrap','search','get','save','maintain']);ap.add_argument('--retry-job');ap.add_argument('--view-job');ap.add_argument('--attempt-id');ap.add_argument('--next-from-job')
    for x in ('action','id','request-id','kind','provenance','state','part','match','combine','view','cursor','source-id','output-parent','input-path','format','mode','phase','source-root','source-format','review-report-file','target-store-id','binding-store-id','binding-workspace-reference','expected-old-store-id','initial-policies-file'):ap.add_argument('--'+x)
    for x in ('expected-revision','revision','limit','budget-bytes','priority','offset','deadline-sec','max-errors','max-bytes'):ap.add_argument('--'+x,type=int)
    ap.add_argument('--required',action='store_true');ap.add_argument('--title-file');ap.add_argument('--body-file');ap.add_argument('--summary-file');ap.add_argument('--set-file');ap.add_argument('--patch-old-file');ap.add_argument('--patch-new-file');ap.add_argument('--body-replace-file');ap.add_argument('--expected-body-sha256');ap.add_argument('--term-file',action='append');ap.add_argument('--field',action='append');ap.add_argument('--filter-kind',action='append');ap.add_argument('--filter-state',action='append');ap.add_argument('--filter-tag',action='append');ap.add_argument('--updated-from');ap.add_argument('--updated-before');ap.add_argument('--alias-file',action='append');ap.add_argument('--tag-file',action='append');ap.add_argument('--source-type',action='append');ap.add_argument('--source-locator-file',action='append');ap.add_argument('--source-note-file',action='append')
    a=ap.parse_args();parent=Path(a.job_parent).resolve();parent.mkdir(parents=True,exist_ok=True)
    modes=[('call',a.op is not None),('retry',a.retry_job is not None),('view',a.view_job is not None),('next',a.next_from_job is not None)]
    selected=[name for name,active in modes if active]
    job=(a.retry_job if a.retry_job is not None else a.view_job if a.view_job is not None else a.next_from_job if a.next_from_job is not None else secrets.token_hex(8));root=parent/job
    started_core=False;op=a.op;target=None;target_id=None;attempt_id=None;pin_target=False;retry=a.retry_job is not None;view_mode=a.view_job is not None;next_mode=a.next_from_job is not None
    try:
        if len(selected)!=1:raise ValueError('specify exactly one call, retry, view, or next mode')
        if retry or view_mode or next_mode:
            source_job=a.retry_job if retry else a.view_job if view_mode else a.next_from_job
            root,request,original_response,saved,old,old_raw,recorded=saved_job(parent,source_job,host,a.project_id,allow_missing_transport=(retry or view_mode));job=source_job
            target=read_target(root,host,a.project_id,digest(request.read_bytes()))
            if a.attempt_id is not None and not view_mode:raise ValueError('attempt-id requires view-job')
            bound=not is_unbound_request(saved)
            if target is not None and old is not None:
                if old.get('store_id') is not None and old['store_id']!=target['store_id']:raise ValueError('BINDING_CONFLICT')
                if old['status'] in ('OK','INCOMPLETE') and old.get('store_id')!=target['store_id']:raise ValueError('BINDING_CONFLICT')
            if bound and target is None and old is not None and type(old.get('store_id')) is str and re.fullmatch(r'[0-9a-f]{32}',old['store_id']):
                target={'store_id':old['store_id']}
            if bound and target is not None and target.get('store_id') is not None:
                if current_store_id(a.data_home,host,a.project_id)!=target['store_id']:raise ValueError('BINDING_CONFLICT')
            if bound and (retry or next_mode) and (target is None or target.get('store_id') is None):raise ValueError('original target store is unverified')
            if retry:
                pin_target=True;op=saved['op']
                if target is None:
                    if old is None:raise ValueError('request-only job has no original target store proof')
                    store=old.get('store_id')
                    if type(store)is not str or not re.fullmatch(r'[0-9a-f]{32}',store):raise ValueError('retry target store is unverified')
                    target={'store_id':store}
                attempt_id=secrets.token_hex(8);attempt=contained_path(root/'attempts'/attempt_id,root);attempt.mkdir(parents=True,exist_ok=False);response=attempt/'response.json';stderr=attempt/'stderr.log'
            elif view_mode:
                response_ref='response.json';attempt_id=None
                if a.attempt_id is not None:
                    if not re.fullmatch(r'[0-9a-f]{16}',a.attempt_id):raise ValueError('invalid attempt ID')
                    attempt_id=a.attempt_id;attempt=contained_path(root/'attempts'/attempt_id,root);ar=contained_path(attempt/'response.json',root)
                    if not ar.is_file():raise ValueError('attempt response missing')
                    candidate,candidate_raw=parse_saved_response(ar)
                    apath=contained_path(attempt/'adapter.json',root)
                    recorded_attempt=json.loads(apath.read_bytes().decode('utf-8','strict'),object_pairs_hook=pairs) if apath.is_file() else None
                    if type(recorded_attempt)is not dict or recorded_attempt.get('attempt_id')!=attempt_id or recorded_attempt.get('files',{}).get('response')!={'path':f'attempts/{attempt_id}/response.json','sha256':digest(candidate_raw),'size_bytes':len(candidate_raw)}:raise ValueError('attempt response integrity mismatch')
                    if recorded_attempt.get('job_id')!=job or recorded_attempt.get('op')!=saved['op'] or candidate['op']!=saved['op'] or recorded_attempt.get('status')!=candidate['status'] or recorded_attempt.get('code')!=candidate['code']:raise ValueError('attempt response envelope mismatch')
                    if bound and (target is None or recorded_attempt.get('target_store_id')!=target['store_id'] or (candidate.get('store_id') is not None and candidate['store_id']!=target['store_id']) or (candidate['status'] in ('OK','INCOMPLETE') and candidate.get('store_id')!=target['store_id'])):raise ValueError('BINDING_CONFLICT')
                    old,old_raw=candidate,candidate_raw;response_ref=f'attempts/{attempt_id}/response.json'
                elif old is None or old_raw is None:raise ValueError('original response missing; specify a verified attempt ID')
                full=view_text(old);offset=0 if a.offset is None else a.offset;maximum=1024 if a.max_bytes is None else a.max_bytes
                if not 512<=maximum<=1536:raise ValueError('view max-bytes must be 512..1536')
                piece,total,nxt,sha=utf8_range(full,offset,maximum)
                views=contained_path(root/'views',root);views.mkdir(exist_ok=True);out=views/f'view-{attempt_id or "original"}-{offset}-{secrets.token_hex(4)}.txt'
                with open(out,'xb') as stream:stream.write(piece);stream.flush();os.fsync(stream.fileno())
                env={'adapter_version':1,'op':old['op'],'status':old['status'],'code':old['code'],'outcome':'CONFIRMED','core_exit':CONTRACT[old['code']]['exit'],'core_succeeded':old['status']=='OK','replayed':old['data'].get('replayed') if isinstance(old.get('data'),dict) else None,'bootstrap_complete':False,'required_remaining':old['data'].get('required_remaining') if isinstance(old.get('data'),dict) else None,'legacy_review_pending':old['data'].get('legacy_review_pending') if isinstance(old.get('data'),dict) else None,'has_more':old.get('next') is not None,'warning_count':len(old['warnings']),'job_id':job,'job_path':str(root),'view_range':{'offset_bytes':offset,'returned_bytes':len(piece),'full_bytes':total,'next_offset_bytes':nxt,'full_sha256':sha},'files':{'response':{'path':response_ref,'sha256':digest(old_raw),'size_bytes':len(old_raw)},'view':{'path':out.relative_to(root).as_posix(),'sha256':digest(piece),'size_bytes':len(piece)}}}
                if attempt_id is not None:env['attempt_id']=attempt_id
                if target is not None:env['target_store_id']=target.get('store_id')
                print(json.dumps(env,ensure_ascii=False,separators=(',',':')));return 0
            elif next_mode:
                pin_target=True
                if not bound or saved['op'] not in ('bootstrap','get','search') or type(old.get('next'))is not str or not old['next']:raise ValueError('job has no usable next cursor')
                op=saved['op'];new_request=dict(saved);new_params=dict(saved['params']);new_params['cursor']=old['next'];new_request['params']=new_params
                new_job=secrets.token_hex(8);root=parent/new_job;job=new_job
                request,request_hash,_=write_new(root,new_request);save_target(root,host,a.project_id,target.get('store_id') if target else old.get('store_id'),request_hash);response=root/'response.json';stderr=root/'stderr.log'
        else:
            op=a.op;new_req=build_request(a,host,op);request,request_hash,_=write_new(root,new_req)
            if not is_unbound_request(new_req):
                pin_target=True;target_id=current_store_id(a.data_home,host,a.project_id);save_target(root,host,a.project_id,target_id,request_hash)
            else:pin_target=False;target_id=None
            response=root/'response.json';stderr=root/'stderr.log'
        core=Path(__file__).with_name('memory_core.py');started_core=True
        expected=(target.get('store_id') if target is not None else target_id)
        code,value,raw=invoke(core,a.data_home,request,response,stderr,timeout=operation_timeout(request),expected_store_id=(('none' if expected is None else expected) if pin_target else None));env=envelope(value['code'],value['status'],op,code,job,response,raw,parent,attempt_id if retry else None,expected);save_adapter_record(response,env)
    except Exception as exc:
        binding_conflict='BINDING_CONFLICT' in str(exc)
        name='ADAPTER_INPUT_INVALID' if binding_conflict else 'ADAPTER_RESPONSE_INVALID' if str(exc)=='ADAPTER_RESPONSE_INVALID' else 'ADAPTER_IO_ERROR'
        env={'adapter_version':1,'op':op,'status':'ERROR','code':name,'outcome':'NOT_RUN' if binding_conflict or not started_core else 'UNKNOWN','core_exit':None,'core_succeeded':False,'bootstrap_complete':False,'required_remaining':None,'legacy_review_pending':None,'has_more':False,'warning_count':1,'job_id':job if root.exists() else None,'job_path':str(root) if root.exists() else None,'files':{}}
        if binding_conflict:env['reason_code']='BINDING_CONFLICT'
        if target is not None:env['target_store_id']=target.get('store_id')
        elif target_id is not None:env['target_store_id']=target_id
        code=CONTRACT[name]['exit'] if name in CONTRACT else 4
    print(__import__('json').dumps(env,ensure_ascii=False,separators=(',',':')));return code
if __name__=='__main__':raise SystemExit(main())
