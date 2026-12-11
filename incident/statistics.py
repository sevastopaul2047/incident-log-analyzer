from collections import Counter


def statistics(events):
    severity = Counter(e['severity'] for e in events)
    service = Counter(e['service'] if isinstance(e['service'], str) and e['service'] else 'UNKNOWN' for e in events)
    errors = [e for e in events if e['severity'] in {'ERROR', 'FATAL'}]
    error_service = Counter(e['service'] if isinstance(e['service'], str) and e['service'] else 'UNKNOWN' for e in errors)
    return {'total_events': len(events), 'by_severity': dict(sorted(severity.items())),
            'by_service': dict(sorted(service.items())), 'error_count': len(errors),
            'error_frequency': len(errors) / len(events) if events else 0,
            'errors_by_service': dict(sorted(error_service.items()))}
