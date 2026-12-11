import re
from collections import defaultdict


def repeated_errors(events):
    groups = defaultdict(list)
    for event in events:
        if event['severity'] not in {'ERROR', 'FATAL'}: continue
        pattern = event['message'].lower()
        pattern = re.sub(r'\b[0-9a-f]{8}-[0-9a-f-]{27,}\b', '<id>', pattern)
        pattern = re.sub(r'\b\d+\b', '<n>', pattern)
        pattern = re.sub(r'\s+', ' ', pattern).strip()
        groups[pattern].append(event['event_id'])
    return [{'pattern': pattern, 'count': len(ids), 'event_ids': ids} for pattern, ids in sorted(groups.items(), key=lambda item: (-len(item[1]), item[0])) if len(ids) > 1]
