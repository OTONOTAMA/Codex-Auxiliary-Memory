"""Installed Codex skill entrypoint; route only after current app scope checks."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument('--scope-file', required=True)
    parser.add_argument('--workspace', required=True)
    parser.add_argument('--event', choices=['start', 'resume', 'clear', 'compaction', 'operation'], default='operation')
    parser.add_argument('--check-scope', action='store_true')
    parser.add_argument('adapter_args', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    started = False
    try:
        settings = json.loads(Path(__file__).parents[1].joinpath('deployment.json').read_text(encoding='utf-8'))
        runtime = Path(settings['runtime'])
        sys.path.insert(0, str(runtime))
        from codex_host import load_json, select_scope
        evidence = Path(args.scope_file)
        if evidence.stat().st_size > 2 * 1024 * 1024:
            raise ValueError('scope too large')
        session = os.environ.get('CODEX_SESSION_ID', '')
        project = select_scope(load_json(evidence.read_bytes()), session, args.workspace)
        codex_home = Path(os.environ.get('CODEX_HOME') or Path.home() / '.codex')
        registry = load_json((codex_home / 'chat-services/projects.json').read_bytes())
        route = registry.get(project, {})
        if route.get('engine') != 'shared-memory-v1':
            raise ValueError('project has not adopted v1')
        if Path(route['runtime']).resolve() != runtime.resolve():
            raise ValueError('runtime route mismatch')
        if Path(route['path']).resolve() != Path(args.workspace).resolve():
            raise ValueError('workspace route mismatch')
        command = [sys.executable, '-I', '-B', '-X', 'utf8', str(runtime / 'codex_host.py'),
                   '--scope-file', str(evidence), '--workspace', args.workspace,
                   '--data-home', route['memory'], '--job-base', str(codex_home / 'chat-state/shared-memory-jobs'),
                   '--event', args.event]
        if args.check_scope:
            command.append('--check-scope')
        command.extend(args.adapter_args)
        started = True
        return subprocess.run(command, stdin=subprocess.DEVNULL, timeout=680).returncode
    except Exception as exc:
        print(json.dumps({'layer': 'codex_deployment', 'status': 'ERROR',
                          'code': 'DEPLOYMENT_ROUTE_UNVERIFIED', 'outcome': 'UNKNOWN' if started else 'NOT_RUN',
                          'diagnostic': type(exc).__name__}, separators=(',', ':')))
        return 4


if __name__ == '__main__':
    raise SystemExit(main())
