def build_timeline(events):
    # UTC timestamps sort lexically only after padding fractions; use datetime instead.
    from datetime import datetime
    known = [e for e in events if e['timestamp_status'] == 'normalized']
    known.sort(key=lambda e: datetime.fromisoformat(e['timestamp'].replace('Z', '+00:00')))
    unknown = [e for e in events if e['timestamp_status'] != 'normalized']
    return known + unknown
