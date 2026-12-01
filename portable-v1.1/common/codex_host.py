#!/usr/bin/env python3
"""Agent-assisted Codex scope selection; app snapshots are evidence, not a credential."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from adapter_common import canonical, pairs


def load_json(raw):
    return json.loads(raw.decode('utf-8', 'strict'), object_pairs_hook=pairs,
                      parse_constant=lambda _: (_ for _ in ()).throw(ValueError('invalid number')))


def payload(value):
    """Accept official tool payload or the tool's MCP text envelope."""
    if type(value) is not dict:
        raise ValueError('app payload must be an object')
    if 'content' in value:
        if value.get('isError'):
            raise ValueError('app tool failed')
        blocks = value['content']
        if type(blocks) is not list or len(blocks) != 1 or blocks[0].get('type') != 'text':
            raise ValueError('ambiguous app response')
        value = load_json(blocks[0]['text'].encode('utf-8'))
    if type(value) is not dict:
        raise ValueError('invalid app payload')
    return value


def select_scope(evidence, session_id, workspace):
    if not re.fullmatch(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}', session_id or ''):
        raise ValueError('exact CODEX_SESSION_ID is required')
    if type(evidence) is not dict or set(evidence) != {'threads', 'projects'}:
        raise ValueError('threads and projects app results are required')
    threads, projects = payload(evidence['threads']), payload(evidence['projects'])
    if threads.get('unavailableHosts') or threads.get('unavailableSources'):
        raise ValueError('app listing is incomplete; obtain complete local evidence')
    rows = threads.get('pinnedThreads', []) + threads.get('threads', [])
    matches = [x for x in rows if type(x) is dict and x.get('id') == session_id]
    if len(matches) != 1:
        raise ValueError('exact session is missing or ambiguous; page app history if needed')
    thread = matches[0]
    project_id = thread.get('projectId')
    if thread.get('kind') != 'codex' or thread.get('hostId') != 'local' or type(project_id) is not str or not project_id:
        raise ValueError('session has no confirmed local Codex project')
    found = [x for x in projects.get('projects', []) if type(x) is dict and x.get('projectId') == project_id]
    if len(found) != 1:
        raise ValueError('project is missing or ambiguous')
    project = found[0]
    path = project.get('path')
    if project.get('projectKind') != 'local' or project.get('hostId') != 'local' or type(path) is not str or not Path(path).is_absolute():
        raise ValueError('configured local project path is unavailable')
    if not Path(workspace).is_absolute() or Path(path).resolve() != Path(workspace).resolve():
        raise ValueError('configured project path does not match selected workspace')
    return project_id


def adapter_arguments(arguments, event):
    arguments = list(arguments)
    if arguments[:1] == ['--']:
        arguments.pop(0)
    reserved = ('--project-id', '--job-parent', '--data-home')
    for arg in arguments:
        flag = arg.split('=', 1)[0]
        if arg == '--' or (flag.startswith('--') and any(x.startswith(flag) for x in reserved)):
            raise ValueError('host-owned routing options cannot be overridden')
    if event != 'operation':
        if arguments:
            raise ValueError('lifecycle events run bootstrap only')
        return ['--op', 'bootstrap']
    if not arguments:
        raise ValueError('an adapter operation is required')
    return arguments


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument('--scope-file', required=True)
    parser.add_argument('--workspace', required=True)
    parser.add_argument('--data-home', required=True)
    parser.add_argument('--job-base', required=True)
    parser.add_argument('--event', choices=['start', 'resume', 'clear', 'compaction', 'operation'], default='operation')
    parser.add_argument('--check-scope', action='store_true')
    parser.add_argument('adapter_args', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    started = False
    try:
        source = Path(args.scope_file)
        if source.stat().st_size > 2 * 1024 * 1024:
            raise ValueError('app evidence exceeds 2MiB')
        raw = source.read_bytes()
        session = os.environ.get('CODEX_SESSION_ID', '')
        project = select_scope(load_json(raw), session, args.workspace)
        if args.check_scope:
            if args.adapter_args:
                raise ValueError('scope check does not execute an operation')
            print(json.dumps({'layer': 'codex_host', 'status': 'OK', 'project_id': project,
                              'selection': 'agent_supplied_app_snapshot_checked'}, separators=(',', ':')))
            return 0
        forwarded = adapter_arguments(args.adapter_args, args.event)
        parent = Path(args.job_base).resolve() / session / hashlib.sha256(project.encode('utf-8')).hexdigest()
        command = [sys.executable, '-I', '-B', '-X', 'utf8', str(Path(__file__).with_name('codex_adapter.py')),
                   '--project-id', project, '--data-home', args.data_home, '--job-parent', str(parent), *forwarded]
        started = True
        process = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, timeout=670)
        envelope = load_json(process.stdout)
        if type(envelope) is not dict or envelope.get('adapter_version') != 1:
            raise ValueError('invalid adapter envelope')
        job = envelope.get('job_path')
        if job:
            jobpath = Path(job).resolve()
            if jobpath.parent != parent or not re.fullmatch('[0-9a-f]{16}', jobpath.name):
                raise ValueError('adapter job is outside session/project route')
            receipt = {'format': 1, 'event': args.event,
                       'session_sha256': hashlib.sha256(session.encode()).hexdigest(),
                       'project_sha256': hashlib.sha256(project.encode()).hexdigest(),
                       'app_evidence_sha256': hashlib.sha256(raw).hexdigest(),
                       'selection': 'agent_supplied_app_snapshot_checked'}
            # Each invocation, including retry/view, gets its own immutable receipt.
            import secrets
            with open(jobpath / ('host-' + secrets.token_hex(8) + '.json'), 'xb') as stream:
                stream.write(canonical(receipt) + b'\n')
        sys.stdout.buffer.write(process.stdout)
        return process.returncode
    except Exception as exc:
        # No raw exception, path, snapshot, or memory content enters the compact report.
        print(json.dumps({'layer': 'codex_host', 'status': 'ERROR',
                          'code': 'HOST_EXECUTION_UNCONFIRMED' if started else 'HOST_SCOPE_OR_INPUT_INVALID',
                          'outcome': 'UNKNOWN' if started else 'NOT_RUN',
                          'diagnostic': type(exc).__name__}, separators=(',', ':')))
        return 4


if __name__ == '__main__':
    raise SystemExit(main())
