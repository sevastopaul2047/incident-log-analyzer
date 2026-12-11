from datetime import datetime, timezone


def normalize_timestamp(value):
    if value is None or value == '':
        return None, 'missing'
    if not isinstance(value, str):
        return None, 'invalid'
    try:
        parsed = datetime.fromisoformat(value.strip().replace('Z', '+00:00').replace('z', '+00:00').replace(',', '.'))
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            return parsed.isoformat(), 'timezone_ambiguous'
        return parsed.astimezone(timezone.utc).isoformat().replace('+00:00', 'Z'), 'normalized'
    except (ValueError, OverflowError):
        return None, 'invalid'


def normalize_severity(value):
    if value is None or value == '':
        return 'UNKNOWN'
    value = str(value).strip().upper()
    return {'WARNING': 'WARN', 'CRITICAL': 'FATAL', 'CRIT': 'FATAL', 'ERR': 'ERROR'}.get(value, value)
