"""Codex host routing integration, using isolated stores and synthetic app results."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import codex_host as host

SESSION = '00000000-0000-0000-0000-000000000001'


class CodexHostTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.workspace = self.root / 'workspace 日本語 # %'
        self.workspace.mkdir()
        self.home = self.root / 'data'
        self.jobs = self.root / 'jobs'
        self.scope = self.root / 'scope.json'
        self.evidence = {
            'threads': {'threads': [{'id': SESSION, 'kind': 'codex', 'hostId': 'local', 'projectId': 'project-A'}]},
            'projects': {'projects': [{'projectId': 'project-A', 'projectKind': 'local', 'hostId': 'local', 'path': str(self.workspace)}]}}

    def tearDown(self):
        self.temp.cleanup()

    def call(self, *arguments, event='operation', session=SESSION):
        self.scope.write_text(json.dumps(self.evidence), encoding='utf-8')
        command = [sys.executable, '-I', '-B', '-X', 'utf8', str(Path(host.__file__)),
                   '--scope-file', str(self.scope), '--workspace', str(self.workspace),
                   '--data-home', str(self.home), '--job-base', str(self.jobs), '--event', event,
                   '--', *arguments]
        process = subprocess.run(command, env={**os.environ, 'CODEX_SESSION_ID': session},
                                 cwd=self.root, capture_output=True, timeout=20)
        self.assertFalse(process.stderr, process.stderr)
        return json.loads(process.stdout), process.returncode

    def init(self, *extra):
        result, code = self.call('--op', 'maintain', '--action', 'init', *extra)
        self.assertEqual(code, 0, result)
        return result

    def test_scope_missing_wrong_session_and_path_fail_before_writes(self):
        for session in ('', 'not-a-session', SESSION[:-1] + '2'):
            result, code = self.call('--op', 'maintain', '--action', 'init', session=session)
            self.assertEqual(code, 4); self.assertEqual(result['outcome'], 'NOT_RUN')
        self.evidence['projects']['projects'][0]['path'] = str(self.root / 'other')
        result, code = self.call('--op', 'maintain', '--action', 'init')
        self.assertEqual(code, 4); self.assertFalse(self.home.exists()); self.assertFalse(self.jobs.exists())

    def test_projectless_duplicate_remote_and_unavailable_rejected(self):
        import copy
        original = copy.deepcopy(self.evidence)
        for mode in ('projectless', 'duplicate', 'remote', 'unavailable'):
            e = copy.deepcopy(original)
            if mode == 'projectless': e['threads']['threads'][0]['projectId'] = None
            if mode == 'duplicate': e['threads']['pinnedThreads'] = e['threads']['threads']
            if mode == 'remote': e['threads']['threads'][0]['hostId'] = 'remote'
            if mode == 'unavailable': e['threads']['unavailableHosts'] = ['local']
            self.evidence = e
            result, code = self.call('--op', 'maintain', '--action', 'init')
            self.assertEqual(code, 4, mode); self.assertEqual(result['outcome'], 'NOT_RUN')
        self.assertFalse(self.home.exists())

    def test_mcp_envelopes_and_pinned_exact_session(self):
        self.evidence['threads']['pinnedThreads'] = self.evidence['threads'].pop('threads')
        for name in ('threads', 'projects'):
            self.evidence[name] = {'content': [{'type': 'text', 'text': json.dumps(self.evidence[name])}], 'isError': False}
        self.init()

    def test_lifecycle_new_process_bootstrap_and_session_receipts(self):
        self.init()
        seen = set()
        for event in ('start', 'resume', 'clear', 'compaction'):
            result, code = self.call(event=event)
            self.assertEqual(code, 0); self.assertTrue(result['bootstrap_complete'])
            job = Path(result['job_path']); self.assertIn(SESSION, job.parts)
            receipts = list(job.glob('host-*.json')); self.assertEqual(len(receipts), 1)
            self.assertEqual(json.loads(receipts[0].read_bytes())['event'], event)
            self.assertNotIn(job.name, seen); seen.add(job.name)

    def test_uninitialized_bootstrap_does_not_initialize_or_report_complete(self):
        result, code = self.call(event='start')
        self.assertNotEqual(code, 0); self.assertEqual(result['code'], 'NOT_INITIALIZED')
        self.assertFalse(result['bootstrap_complete']); self.assertFalse(self.home.exists())

    def test_routing_overrides_and_lifecycle_writes_rejected(self):
        for option in ('--project-id', '--proj', '--data-home=other', '--job-parent'):
            result, code = self.call('--op', 'maintain', '--action', 'init', option, 'other')
            self.assertEqual(code, 4); self.assertEqual(result['outcome'], 'NOT_RUN')
        result, code = self.call('--op', 'save', event='compaction')
        self.assertEqual(code, 4); self.assertFalse(self.home.exists())

    def test_save_search_get_exact_retry_and_project_change(self):
        self.init()
        title = self.root / 'title.txt'; title.write_text('日本語 marker', encoding='utf-8')
        body = self.root / 'body.txt'; body.write_text('saved body', encoding='utf-8')
        result, code = self.call('--op', 'save', '--action', 'create', '--request-id', 'host-save-1',
                                 '--kind', 'fact', '--provenance', 'user_stated', '--title-file', str(title), '--body-file', str(body))
        self.assertEqual(code, 0, result); job = result['job_id']
        request_path = Path(result['job_path']) / 'request.json'; original = request_path.read_bytes()
        saved = json.loads((Path(result['job_path']) / 'response.json').read_bytes()); item_id = saved['data']['id']
        retry, code = self.call('--retry-job', job)
        self.assertEqual(code, 0, retry); self.assertTrue(retry['replayed']); self.assertEqual(request_path.read_bytes(), original)
        found, code = self.call('--op', 'search', '--term-file', str(title))
        self.assertEqual(code, 0, found)
        response = json.loads((Path(found['job_path']) / 'response.json').read_bytes())
        self.assertEqual(response['data']['returned_count'], 1)
        got, code = self.call('--op', 'get', '--id', item_id)
        self.assertEqual(code, 0, got)
        self.evidence['threads']['threads'][0]['projectId'] = 'project-B'
        self.evidence['projects']['projects'][0]['projectId'] = 'project-B'
        changed, code = self.call('--retry-job', job)
        self.assertNotEqual(code, 0); self.assertEqual(changed['outcome'], 'NOT_RUN')
        self.assertEqual(request_path.read_bytes(), original)

    def test_incomplete_bootstrap_continuation_and_view(self):
        policies = self.root / 'policies.json'
        policies.write_text(json.dumps([{'title': f'p{i}', 'kind': 'policy', 'provenance': 'user_stated',
                                         'state': 'active', 'required': True, 'body': 'a' * 1000} for i in range(20)]), encoding='utf-8')
        self.init('--initial-policies-file', str(policies))
        result, code = self.call('--op', 'bootstrap', '--budget-bytes', '8192')
        self.assertEqual(code, 0); self.assertEqual(result['status'], 'INCOMPLETE'); self.assertFalse(result['bootstrap_complete'])
        first = result
        for _ in range(30):
            if not result['has_more']: break
            result, code = self.call('--next-from-job', result['job_id'])
            self.assertEqual(code, 0, result)
        self.assertTrue(result['bootstrap_complete'], result)
        view, code = self.call('--view-job', first['job_id'], '--offset', '0', '--max-bytes', '512')
        self.assertEqual(code, 0, view); self.assertLessEqual(view['view_range']['returned_bytes'], 512)
        # A saved-response modification is refused before another core invocation.
        response = Path(first['job_path']) / 'response.json'
        response.write_bytes(response.read_bytes().replace(b'aaaaaaaa', b'bbbbbbbb'))
        result, code = self.call('--next-from-job', first['job_id'])
        self.assertNotEqual(code, 0); self.assertEqual(result['outcome'], 'NOT_RUN')

    def test_resumed_project_change_does_not_reuse_previous_binding(self):
        self.init()
        self.evidence['threads']['threads'][0]['projectId'] = 'project-B'
        self.evidence['projects']['projects'][0]['projectId'] = 'project-B'
        result, code = self.call(event='resume')
        self.assertNotEqual(code, 0); self.assertEqual(result['code'], 'BINDING_MISSING')
        self.assertFalse(result['bootstrap_complete'])

    def test_receipt_does_not_copy_other_chats_or_memory_content(self):
        self.evidence['threads']['threads'].append({'id': 'other-chat', 'title': 'PRIVATE_SENTINEL'})
        result = self.init()
        receipts = list(Path(result['job_path']).glob('host-*.json'))
        self.assertEqual(len(receipts), 1)
        raw = receipts[0].read_text(encoding='utf-8')
        self.assertNotIn('PRIVATE_SENTINEL', raw); self.assertNotIn('project-A', raw)
        self.assertNotIn(SESSION, raw)


if __name__ == '__main__':
    unittest.main(verbosity=2)
