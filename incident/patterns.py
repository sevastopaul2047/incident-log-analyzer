import re
from collections import defaultdict


def normalize_message(message):
    pattern = re.sub(r'\b[0-9a-f]{8}-[0-9a-f-]{27,}\b', '<id>', message.lower())
    pattern = re.sub(r'\b\d+\b', '<n>', pattern)
    return ' '.join(pattern.split())


def repeated_errors(events):
    groups = defaultdict(list)
    for event in events:
        if event['severity'] not in {'ERROR', 'FATAL'}: continue
        pattern = normalize_message(event['message'])
        groups[pattern].append(event['event_id'])
    return [{'pattern': pattern, 'count': len(ids), 'event_ids': ids} for pattern, ids in sorted(groups.items(), key=lambda item: (-len(item[1]), item[0])) if len(ids) > 1]
