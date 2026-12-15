"""Explicit remote/IT and country-ID vacancy scopes."""
import re
from urllib.parse import urlsplit, urlunsplit, parse_qs, urlencode

IT_ROLES = frozenset('156 160 10 12 150 25 165 34 36 73 155 96 164 104 157 107 112 113 148 114 116 121 124 125 126'.split())
REMOTE_MARKERS = ('remote', 'удалён', 'удален', 'дистанцион', 'work from home')

_NEGATED_REMOTE_RE = re.compile(
    r'(?i)(?:^|[\s,(;/.-])(?:без|не|no|not|non[\s-])\s+'
    r'(?:удалён\w*|удален\w*|дистанцион\w*|remote\b|work\s+from\s+home\b)'
)
_REMOTE_TEXT_RE = re.compile(
    r'(?i)(?:\bremote\b|\bwork\s+from\s+home\b|'
    r'(?:^|[^\w])(?:удалённ\w*|удаленн\w*|удалёнк\w*|удаленк\w*|дистанцион\w*))'
)


def remote_it_filters(filters):
    return {**filters, 'professional_role': sorted(IT_ROLES, key=int), 'schedule': 'remote', 'work_format': 'REMOTE'}


def remote_it_url(url):
    parts = urlsplit(url)
    query = remote_it_filters(parse_qs(parts.query, keep_blank_values=True))
    return urlunsplit(parts._replace(query=urlencode(query, doseq=True)))


def scope_metadata(item):
    area = item.get('area')
    address = item.get('address')
    out = {key: item.get(key) for key in ('professional_roles', 'work_format', 'schedule')} | {
        'work_schedules': item.get('work_schedules') or [],
        'card_text': item.get('card_text') or '',
        'area_id': str(area.get('id') or area.get('@id') or '') if isinstance(area, dict) else '',
        'location': area.get('name', '') if isinstance(area, dict) else str(area or ''),
        'address': address.get('raw', '') if isinstance(address, dict) else str(address or ''),
    }
    if item.get('country_id'):
        out['country_id'] = str(item['country_id'])
    return out


def is_remote_vacancy(meta):
    """Return True when a vacancy is remote-only (not eligible for onsite relocation)."""
    meta = meta if isinstance(meta, dict) else {}
    formats = meta.get('work_format')
    if isinstance(formats, list):
        fmt_ids = [str(item.get('id')).upper() for item in formats if isinstance(item, dict) and item.get('id')]
        if fmt_ids:
            return all(fmt == 'REMOTE' for fmt in fmt_ids)
    sched_ids = set()
    schedule = meta.get('schedule')
    if isinstance(schedule, dict) and schedule.get('id'):
        sched_ids.add(str(schedule['id']).lower())
    for item in meta.get('work_schedules') or []:
        if item:
            sched_ids.add(str(item).lower())
    if sched_ids:
        return sched_ids == {'remote'}
    text = ' '.join(str(meta.get(key) or '') for key in ('location', 'address', 'card_text'))
    if not text.strip():
        return False
    cleaned = _NEGATED_REMOTE_RE.sub(' ', text)
    return bool(_REMOTE_TEXT_RE.search(cleaned))


def remote_it_rejection(meta):
    roles = meta.get('professional_roles')
    if not isinstance(roles, list) or not roles:
        return 'scope_unknown'
    ids = {str(role.get('id')) for role in roles if isinstance(role, dict)}
    if not ids & IT_ROLES:
        return 'not_it'
    formats = meta.get('work_format')
    if isinstance(formats, list) and formats:
        return None if any(isinstance(item, dict) and item.get('id') == 'REMOTE' for item in formats) else 'not_remote'
    schedule = meta.get('schedule')
    if isinstance(schedule, dict) and schedule.get('id'):
        return None if schedule['id'] == 'remote' else 'not_remote'
    return 'scope_unknown'


def vacancy_scope_rejection(meta, *, remote_it_only=False, local_country_only=False,
                            local_country_id='', relocation_country_only=False,
                            relocation_country_ids=()):
    """Return None when a candidate satisfies at least one enabled scope."""
    meta = meta if isinstance(meta, dict) else {}
    if not (local_country_only or relocation_country_only):
        return remote_it_rejection(meta) if remote_it_only else None
    country_id = str(meta.get('country_id') or '').strip()
    local_id = str(local_country_id or '').strip()
    relocation_ids = {str(x).strip() for x in (relocation_country_ids or ()) if str(x or '').strip()}
    if remote_it_only and remote_it_rejection(meta) is None:
        return None
    if local_country_only and local_id and country_id == local_id:
        return None
    if relocation_country_only and country_id and not is_remote_vacancy(meta) and country_id in relocation_ids:
        return None
    if not remote_it_only:
        if local_country_only and not relocation_country_only and not local_id:
            return 'local_country_unset'
        if not country_id:
            return 'location_unknown'
    return 'vacancy_outside_scope'
