"""Validate explicit work plans and hash the task's selected local evidence."""

from hashlib import file_digest
from pathlib import Path, PurePosixPath
import re
from stat import FILE_ATTRIBUTE_REPARSE_POINT


WORK_MODES = {
    'quick': ('create', 'materials', ('pptx', 'both')),
    'coauthor': ('create', 'theme', ('pptx', 'both')),
    'update': ('edit', 'edit', ('pptx',)),
    'localize': ('translate', 'translate', ('pptx',)),
    'html_report': ('html', 'html_report', ('html',)),
}

READERS = {
    '.docx': 'word', '.xlsx': 'spreadsheet', '.csv': 'spreadsheet',
    '.pdf': 'pdf', '.pptx': 'powerpoint', '.png': 'image', '.jpg': 'image',
    '.jpeg': 'image', '.webp': 'image', '.txt': 'text', '.md': 'text', '.json': 'text',
}


def validate_plan(mode, plan):
    if not isinstance(plan, dict) or set(plan) != {'workflow', 'output'}:
        raise ValueError('Plan requires workflow and output')
    if not all(isinstance(value, str) for value in plan.values()):
        raise ValueError('Plan fields must be strings')
    spec = WORK_MODES.get(plan['workflow'])
    if not spec or mode != spec[0] or plan['output'] not in spec[2]:
        raise ValueError('Plan must match task mode and a supported output intention')
    return plan


def _fields(record, required, optional=()):
    if not isinstance(record, dict) or not set(required) <= set(record) <= set(required) | set(optional):
        raise ValueError('Material record has missing or unsupported fields')


def _text(value, limit=800):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError('Material text must be nonempty and bounded')
    return value.strip()


def _entries(items, limit):
    if not isinstance(items, list) or len(items) > limit:
        raise ValueError('Material list is invalid or exceeds the task limit')
    return items


def _id(value, seen):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,63}', value) or value in seen:
        raise ValueError('Material IDs must be unique, short stable identifiers')
    seen.add(value)
    return value


def _snapshot(directory, relative):
    relative = _text(relative, 240)
    path = PurePosixPath(relative)
    if (path.is_absolute() or path.as_posix() != relative or len(path.parts) < 2
            or path.parts[0] != 'inputs' or '..' in path.parts or ':' in relative or '\\' in relative):
        raise ValueError('Material path must be a canonical relative file under this task inputs')
    current = directory.resolve()
    for part in path.parts:
        current /= part
        attributes = current.lstat()
        if current.is_symlink() or getattr(attributes, 'st_file_attributes', 0) & FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError('Linked material paths are unsupported')
    if not current.is_file() or not current.resolve().is_relative_to(directory.resolve() / 'inputs'):
        raise ValueError('Material must be a regular file contained in task inputs')
    reader = READERS.get(current.suffix.lower())
    if not reader or attributes.st_size > 128 * 1024 * 1024:
        raise ValueError('Unsupported material format or size over 128 MiB')
    with current.open('rb') as stream:
        sha256 = file_digest(stream, 'sha256').hexdigest()
    after = current.lstat()
    if (after.st_size, after.st_mtime_ns, after.st_ino) != (attributes.st_size, attributes.st_mtime_ns, attributes.st_ino):
        raise ValueError('Material changed while being read')
    return {'path': relative, 'reader': reader, 'size': attributes.st_size, 'sha256': sha256}


def material_ledger(directory, payload):
    _fields(payload, ('files', 'claims', 'gaps'))
    files, claims, gaps = [], [], []
    file_ids, claim_ids, gap_ids, paths = set(), set(), set(), set()
    for item in _entries(payload['files'], 32):
        _fields(item, ('id', 'path', 'provenance', 'usage'))
        identity = _id(item['id'], file_ids)
        snapshot = _snapshot(directory, item['path'])
        # Canonical path equality is case-insensitive on Windows.
        if snapshot['path'].casefold() in paths:
            raise ValueError('Register a material file only once')
        paths.add(snapshot['path'].casefold())
        files.append({'id': identity, **snapshot, 'provenance': _text(item['provenance']), 'usage': _text(item['usage'])})
    for item in _entries(payload['claims'], 100):
        _fields(item, ('id', 'statement', 'status', 'references'), ('metric_basis', 'review_evidence'))
        identity = _id(item['id'], claim_ids)
        status = item['status']
        if status not in ('unverified', 'confirmed', 'conflicting'):
            raise ValueError('Claim status must be unverified, confirmed or conflicting')
        refs = []
        for ref in _entries(item['references'], 12):
            _fields(ref, ('file_id', 'location'))
            if not isinstance(ref['file_id'], str) or ref['file_id'] not in file_ids:
                raise ValueError('Source reference must identify a registered file')
            refs.append({'file_id': ref['file_id'], 'location': _text(ref['location'], 240)})
        if status == 'confirmed' and not refs:
            raise ValueError('Confirmed claims require a source reference')
        if status == 'conflicting' and len({(r['file_id'], r['location']) for r in refs}) < 2:
            raise ValueError('Conflicting claims require two distinct source locations')
        claim = {'id': identity, 'statement': _text(item['statement']), 'status': status, 'references': refs}
        if status == 'confirmed':
            claim['review_evidence'] = _text(item.get('review_evidence'))
        elif 'review_evidence' in item:
            raise ValueError('Review evidence belongs to confirmed claims')
        if 'metric_basis' in item:
            claim['metric_basis'] = _text(item['metric_basis'])
        claims.append(claim)
    for item in _entries(payload['gaps'], 32):
        _fields(item, ('id', 'question'))
        gaps.append({'id': _id(item['id'], gap_ids), 'question': _text(item['question'], 240)})
    return {'files': files, 'claims': claims, 'gaps': gaps}


def changed_materials(directory, state):
    changes = []
    for record in state.get('material_ledger', {}).get('files', []):
        try:
            actual = _snapshot(directory, record['path'])
        except (OSError, ValueError):
            changes.append(record['id'])
        else:
            if actual['sha256'] != record['sha256']:
                changes.append(record['id'])
    return changes


def require_updated_claims(previous, current):
    old_files = {record['id']: record for record in previous.get('files', [])}
    changed = {record['id'] for record in current['files']
               if record['id'] in old_files and any(record[key] != old_files[record['id']][key]
                                                    for key in ('path', 'sha256'))}
    old_claims = {claim['id']: claim for claim in previous.get('claims', [])}
    for claim in current['claims']:
        evidence = claim.get('review_evidence')
        old = old_claims.get(claim['id'], {})
        if (evidence and evidence == old.get('review_evidence')
                and (claim != old or any(ref['file_id'] in changed for ref in claim['references']))):
            raise ValueError('Re-review confirmed claims when their evidence changes, or mark them unverified')
