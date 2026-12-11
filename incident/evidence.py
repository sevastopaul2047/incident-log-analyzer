"""Select complete evidence records and atomic relationship pairs."""
import json
from collections import Counter

from .correlation import instant, signature
from .privacy import redact


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'), allow_nan=False)


def estimate(value):
    # Offline proxy: three ASCII bytes per token, one per non-ASCII byte.
    text = encode(value)
    ascii_count = len(text.encode('ascii', 'ignore'))
    return (ascii_count + 2) // 3 + len(text.encode()) - ascii_count


def clip(value, limit):
    clean = redact(value)
    return clean if len(clean) <= limit else clean[:limit] + '…'


def distribution(counts):
    safe = Counter()
    for label, count in counts.items():
        safe[clip(label, 64)] += count
    top = dict(safe.most_common(12))
    return {'counts': top, 'other_count': sum(counts.values()) - sum(top.values())}


def select(report, budget):
    timeline = report['timeline']
    stats = report['statistics']
    limitations = Counter(item for e in timeline for item in e['limitations'])
    groups, positions = {}, {}
    for i, e in enumerate(timeline):
        positions[e['event_id']] = i
        key = (e['service'], e['severity'], signature(e))
        group = groups.setdefault(key, {'first': i, 'count': 0, 'first_utc': None, 'last_utc': None})
        group['count'] += 1
        if e['timestamp_status'] == 'normalized':
            group['first_utc'] = group['first_utc'] or e['timestamp']
            group['last_utc'] = e['timestamp']
    package = dict(total_events=len(timeline), error_count=stats['error_count'],
                   error_frequency=stats['error_frequency'], limitations=dict(limitations),
                   events=[], relationships=[])
    for field in ('by_service', 'by_severity', 'errors_by_service'):
        package[field] = distribution(stats[field])
    selected, represented = set(), set()
    used = estimate(package)

    def add(indices, link=None):
        nonlocal used
        if used + 30 > budget:
            return
        records, keys = [], []
        for i in indices:
            if i in selected:
                continue
            e = timeline[i]
            key = (e['service'], e['severity'], signature(e))
            if key in represented and not link:
                return
            record = {k: e[k] for k in ('event_id', 'timestamp', 'timestamp_status', 'limitations')}
            record.update(service=clip(e['service'], 64) if e['service'] else None,
                          severity=clip(e['severity'], 24), message=clip(e['message'], 384))
            group = groups[key]
            if group['count'] > 1:
                record['group'] = {k: group[k] for k in ('count', 'first_utc', 'last_utc')}
                record['group']['pattern'] = signature({'message': record['message']})
            records.append(record)
            keys.append(key)
        cost = sum(estimate(r) + 1 for r in records) + (estimate(link) + 1 if link else 0)
        if used + cost > budget:
            return
        used += cost
        selected.update(indices)
        represented.update(keys)
        package['events'].extend(records)
        if link:
            package['relationships'].append(link)

    failures = [g for (_, level, _), g in groups.items() if level in ('ERROR', 'FATAL')]
    warnings = [g for (_, level, _), g in groups.items() if level == 'WARN']
    rare = sorted(failures, key=lambda g: (g['count'], timeline[g['first']]['severity'] != 'FATAL'))
    frequent = sorted(failures, key=lambda g: -g['count'])
    for subset in (rare[:1], warnings[:1], frequent[:1], failures[:1]):
        for g in subset:
            add([g['first']])

    def include_links(links):
        for link in links:
            compact = {k: link[k] for k in ('event_ids', 'seconds', 'strength', 'signals')}
            add([positions[eid] for eid in link['event_ids']], compact)

    links = report['relationships']
    include_links(links[:3])
    for g in rare[:3] + frequent[:3] + failures[:1]:
        i = g['first']
        time = instant(timeline[i])
        for j in (i - 1, i + 1):
            if time and 0 <= j < len(timeline):
                neighbor = instant(timeline[j])
                if neighbor and abs((neighbor - time).total_seconds()) <= 60:
                    add([j])
    include_links(links[3:12])
    for g in rare + warnings + list(groups.values()):
        if used + 30 > budget:
            break
        add([g['first']])
    if not selected or estimate(package) > budget:
        raise ValueError('Insufficient evidence budget')
    package['events'].sort(key=lambda r: positions[r['event_id']])
    grouped = sum(groups[k]['count'] for k in represented) - len(selected)
    return package, dict(total_events=len(timeline), selected_events=len(selected),
                         omitted_events=len(timeline) - len(selected), grouped_events=grouped,
                         selected_event_ids=[e['event_id'] for e in package['events']],
                         estimated_evidence_tokens=estimate(package))
