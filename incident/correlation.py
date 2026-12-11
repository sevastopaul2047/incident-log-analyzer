"""Bounded candidate lookup over the Phase 1 timeline."""
import re
from collections import Counter, defaultdict, deque
from datetime import datetime

from .patterns import normalize_message

LIMIT = 200
LEVELS = {'WARN', 'ERROR', 'FATAL'}
ID_TAG = re.compile(r'\b(?:request|trace)[_-]?id\s*[:=]\s*[\w.-]+', re.I)


def signature(event):
    return normalize_message(ID_TAG.sub('', event['message']))


def instant(event):
    if event['timestamp_status'] == 'normalized':
        return datetime.fromisoformat(event['timestamp'].replace('Z', '+00:00'))


def identifier(value):
    return value and value.lower() not in {'none', 'null', '-', 'unknown', 'n/a'} and value.strip('0')


def correlate(timeline, window=30):
    failures = [e for e in timeline if e['severity'] in LEVELS and e['service']]
    names = {e['service'].casefold() for e in failures}
    entries = []
    counts = Counter()
    for event in failures:
        service = event['service'].casefold()
        mentions = set(re.findall(r'[\w.-]+', event['message'][:1024].casefold())) & names
        pattern = signature(event)
        counts[service, pattern] += 1
        entries.append((event, service, pattern, mentions, instant(event)))

    index = defaultdict(lambda: deque(maxlen=4))
    strong, weak = [], []
    for i, (event, service, pattern, mentions, time) in enumerate(entries):
        keys = [(k, event[k]) for k in ('trace_id', 'request_id') if identifier(event[k])]
        if pattern:
            keys.append(('pattern', pattern))
        queries = keys + [('mentions', service)] + [('service', s) for s in sorted(mentions)[:8]]
        candidates = {j for key in queries for j in index.get(key, ())}
        for j in sorted(candidates, reverse=True):
            other, peer, previous, references, start = entries[j]
            if service == peer:
                continue
            delta = (time - start).total_seconds() if time and start else None
            if delta is not None and delta > window:
                continue
            signals = ['shared_' + k for k in ('trace_id', 'request_id')
                       if identifier(event[k]) and event[k] == other[k]]
            linked = bool(signals)
            if service in references or peer in mentions:
                signals.append('service_reference')
            if pattern and pattern == previous:
                signals.append('matching_pattern')
            if not linked and (delta is None or not signals):
                continue
            bucket = strong if linked else weak
            if len(bucket) >= LIMIT:
                continue
            if delta is not None:
                signals.append('within_window')
                if delta > 0:
                    signals.append('ordered_failures')
            if counts[service, pattern] > 1 or counts[peer, previous] > 1:
                signals.append('repetition')
            reason = ' and '.join(s.replace('_', ' ') for s in signals[:2])
            bucket.append(dict(event_ids=[other['event_id'], event['event_id']],
                               services=[other['service'], event['service']], seconds=delta,
                               type='shared_identifier' if linked else 'possible_sequence',
                               strength='strong' if linked else 'heuristic', signals=signals,
                               explanation=f'Possible link based on {reason}. Causation is unknown.'))
        for key in keys + [('service', service)] + [('mentions', s) for s in sorted(mentions)[:8]]:
            index[key].append(i)
    return (strong + weak)[:LIMIT]
