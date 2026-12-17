"""Read one explicitly chosen task without advancing, confirming, rendering or writing."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from state import ROOT, TaskStore, artifacts, blocking_issues, context_hash, fingerprint, now, pending_runs
from intake import changed_materials
sys.path.insert(0, str(ROOT / 'scripts'))


def inspect(workspace, task_id, expected_revision=None):
    started = time.monotonic()
    store = TaskStore(workspace)
    directory = store.directory(task_id)
    if directory == ROOT / 'projects' or not directory.resolve().is_relative_to(ROOT / 'projects'):
        raise ValueError('Recovery checks require one isolated projects task')
    # Reject links before reading metadata or registered output paths.
    for path in (directory, *directory.parents):
        if path.is_symlink() or (hasattr(path, 'is_junction') and path.is_junction()):
            raise ValueError('Linked task directories are unsupported')
        if path == ROOT:
            break
    state_path = directory / 'state.json'
    if state_path.is_symlink() or (hasattr(state_path, 'is_junction') and state_path.is_junction()):
        raise ValueError('Linked state files are unsupported')
    before = hashlib.sha256(state_path.read_bytes()).hexdigest()
    state = store.read(task_id)
    problems = []
    warnings = []
    if expected_revision is not None and expected_revision != state['revision']:
        problems.append({'stage': 'revision', 'reason': 'revision_mismatch'})
    changed = changed_materials(directory, state)
    if changed:
        problems.append({'stage': 'materials', 'reason': 'refresh_ledger_and_reconfirm', 'ids': changed})
    current = artifacts(state)
    context = context_hash(state)
    qa = [r for r in state['runs'].values() if r['status'] == 'passed' and r.get('gate') == 'qa'
          and not r.get('invalidated') and r['context_hash'] == context
          and r.get('artifact_hash') == fingerprint(current)]
    outputs = {item['path']: item for item in current}
    for run in qa:
        for item in run['outputs']:
            outputs[item['path']] = item
    for item in outputs.values():
        try:
            path = Path(item['path'])
            cursor = directory
            for part in path.parts:
                cursor /= part
                if cursor.is_symlink() or (hasattr(cursor, 'is_junction') and cursor.is_junction()):
                    raise ValueError('Linked output files are unsupported')
            store.verify_outputs(directory, [item])
        except (OSError, ValueError) as error:
            problems.append({'stage': 'outputs', 'path': item['path'], 'reason': type(error).__name__})
    unfinished = pending_runs(state)
    if unfinished:
        problems.append({'stage': 'runs', 'reason': 'retry_or_finish_existing_run',
                         'runs': [{'id': r['run_id'], 'status': r['status']} for r in unfinished]})
    if blocking_issues(state):
        problems.append({'stage': 'quality', 'reason': 'unresolved_quality_issues'})
    joint = {'status': 'not_applicable'}
    from html_delivery import enabled, manifest, delivered
    if enabled(state) and 'preview' in state['confirmations']:
        try:
            prepared = manifest(store, state)
            joint = {'status': 'verified', 'prepare_run': prepared['run_id'],
                     'approved_candidate_sha256': state['confirmations']['preview']['data']['candidate_sha256']}
            from html_reports.adapter import compose
            live = fingerprint(compose(store, state)[-1])
            joint['live_input_matches_prepare'] = live == prepared['input_hash']
            joint['generation_from_existing_prepare'] = 'fingerprint_matches' if joint['live_input_matches_prepare'] else 'requires_new_prepare'
            if not joint['live_input_matches_prepare']:
                drift = {'stage': 'prepare', 'reason': 'inputs_or_code_changed_prepare_again_before_generation'}
                (warnings if state['status'] == 'complete' else problems).append(drift)
            if state['status'] == 'complete':
                delivered(store, state)
                joint['fixed_delivery'] = 'verified'
        except (OSError, ValueError, KeyError, TypeError) as error:
            joint['status'] = 'needs_attention'
            problems.append({'stage': 'approved_bundle', 'reason': type(error).__name__, 'detail': str(error)})
    if state['status'] == 'complete' and (not current or not qa):
        problems.append({'stage': 'delivery', 'reason': 'current_outputs_or_qa_missing'})
    after = hashlib.sha256(state_path.read_bytes()).hexdigest()
    if before != after:
        problems.append({'stage': 'concurrency', 'reason': 'state_changed_during_read_retry_read_only'})
    return {'stage': 'task_recovery_check', 'timestamp': now(),
            'status': 'needs_attention' if problems else 'verified',
            'task_id': task_id, 'revision': state['revision'], 'task_stage': state['stage'],
            'task_status': state['status'], 'confirmations': sorted(state['confirmations']),
            'state_sha256_before': before, 'state_sha256_after': after,
            'registered_outputs_checked': len(outputs), 'current_qa_receipts': len(qa),
            'approved_bundle': joint, 'issues': problems, 'warnings': warnings,
            'duration_seconds': round(time.monotonic() - started, 3), 'changes': [],
            'scope': 'read_only_registered_evidence_not_visual_or_semantic_or_host_acceptance',
            'next': 'Retrieve existing delivery; do not regenerate' if state['status'] == 'complete' and not problems
                    else 'Read existing state and resolve the reported boundary before any new write'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace', type=Path, default=ROOT / 'projects')
    parser.add_argument('--task-id', required=True)
    parser.add_argument('--expected-revision', type=int)
    args = parser.parse_args()
    try:
        result = inspect(args.workspace, args.task_id, args.expected_revision)
        code = 0 if result['status'] == 'verified' else 2
    except Exception as error:
        result = {'stage': 'task_recovery_check', 'status': 'failed',
                  'error_type': type(error).__name__, 'error': str(error), 'changes': []}
        code = 1
    print(json.dumps(result, ensure_ascii=False))
    return code


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    raise SystemExit(main())
