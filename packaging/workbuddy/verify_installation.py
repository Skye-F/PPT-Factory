"""Check an extracted Skill's registered files without executing or repairing them."""
import argparse
from datetime import datetime
import hashlib
import importlib.util
import json
from pathlib import Path, PurePosixPath
import re
import sys
import time
from zoneinfo import ZoneInfo


def linked(path):
    return path.is_symlink() or (hasattr(path, 'is_junction') and path.is_junction())


def local(root, name):
    path = PurePosixPath(name)
    if (not isinstance(name, str) or path.is_absolute() or path.as_posix() != name
            or '..' in path.parts or '\\' in name or ':' in name or not path.parts):
        raise ValueError('Noncanonical installation path')
    current = root
    for part in path.parts:
        current /= part
        if linked(current):
            raise ValueError('Linked installation files are unsupported')
    if not current.resolve().is_relative_to(root.resolve()):
        raise ValueError('Installation file escaped the selected directory')
    return current


def sha_file(path):
    before = path.stat()
    with path.open('rb') as stream:
        value = hashlib.file_digest(stream, 'sha256').hexdigest()
    after = path.stat()
    if (before.st_size, before.st_mtime_ns, before.st_ino) != (after.st_size, after.st_mtime_ns, after.st_ino):
        raise ValueError('File changed during verification')
    return value


def inspect(directory, expected_source=None, expected_manifest_sha256=None):
    started = time.monotonic()
    # Keep the selected path spelling long enough to reject directory links.
    root = Path(directory).absolute()
    for parent in (root, *root.parents):
        if linked(parent):
            raise ValueError('Choose a regular extracted package directory')
    for value, length in ((expected_source, 40), (expected_manifest_sha256, 64)):
        if value is not None and not re.fullmatch('[a-f0-9]{' + str(length) + '}', value):
            raise ValueError('Expected source/hash must be a full lowercase SHA')
    manifest_path = local(root, 'MANIFEST.json')
    if manifest_path.stat().st_size > 16 * 1024 * 1024:
        raise ValueError('Installation manifest is too large')
    raw = manifest_path.read_bytes()
    manifest_sha = hashlib.sha256(raw).hexdigest()
    def unique_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('Duplicate manifest key')
            result[key] = value
        return result
    manifest = json.loads(raw, object_pairs_hook=unique_object)
    if manifest.get('schema_version') != 1 or not re.fullmatch('[a-f0-9]{40}', manifest.get('source_commit', '')):
        raise ValueError('Unsupported manifest or missing fixed source')
    files = manifest.get('files')
    if not isinstance(files, dict) or not {'SKILL.md', 'README.md'} <= files.keys() or len(files) > 50000:
        raise ValueError('Missing bounded registered file inventory')
    spec = importlib.util.spec_from_file_location('installation_package_policy', Path(__file__).with_name('build.py'))
    policy = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(policy)
    problems = []
    if expected_source and expected_source != manifest['source_commit']:
        problems.append({'stage': 'version', 'reason': 'source_commit_mismatch'})
    if expected_manifest_sha256 and expected_manifest_sha256 != manifest_sha:
        problems.append({'stage': 'manifest', 'reason': 'manifest_sha256_mismatch'})
    normalized = set()
    for name, expected in files.items():
        if (name.casefold() in normalized or not isinstance(expected, str)
                or not re.fullmatch('[a-f0-9]{64}', expected)):
            raise ValueError('Ambiguous file inventory or invalid registered SHA')
        normalized.add(name.casefold())
        if name not in ('SKILL.md', 'README.md') and not (name.startswith('factory/') and policy.public(name[8:])):
            raise ValueError('Unexpected private or unapproved package member')
        path = local(root, name)
        try:
            actual = sha_file(path)
        except FileNotFoundError:
            problems.append({'stage': 'file', 'path': name, 'reason': 'missing'})
        else:
            if actual != expected:
                problems.append({'stage': 'file', 'path': name, 'reason': 'sha256_mismatch'})
    if manifest_path.read_bytes() != raw:
        problems.append({'stage': 'concurrency', 'reason': 'manifest_changed_during_check'})
    return {'stage': 'workbuddy_installation_integrity', 'timestamp': datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),
            'status': 'needs_attention' if problems else 'verified', 'source_commit': manifest['source_commit'],
            'release_status': manifest.get('release_status', 'unknown'), 'manifest_sha256': manifest_sha,
            'files_checked': len(files), 'issues': problems, 'changes': [],
            'trust_basis': 'externally_pinned_manifest' if expected_manifest_sha256 else 'integrity_only_not_origin_authentication',
            'duration_seconds': round(time.monotonic() - started, 3),
            'scope': 'registered_files_only_unlisted_local_files_not_inspected',
            'environment': 'not_checked', 'workbuddy_ui': 'not_verified', 'receiving_pc': 'not_verified'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--package-root', type=Path, required=True, help='Directory containing MANIFEST.json and factory/')
    parser.add_argument('--expected-source')
    parser.add_argument('--expected-manifest-sha256')
    args = parser.parse_args()
    try:
        result = inspect(args.package_root, args.expected_source, args.expected_manifest_sha256)
        code = 0 if result['status'] == 'verified' else 2
    except Exception as error:
        result = {'stage': 'workbuddy_installation_integrity', 'status': 'failed',
                  'error_type': type(error).__name__, 'error': str(error), 'changes': []}
        code = 1
    print(json.dumps(result, ensure_ascii=False))
    return code


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    raise SystemExit(main())
