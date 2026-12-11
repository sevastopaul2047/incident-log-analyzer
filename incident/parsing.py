import json
import math
import re

from .ingestion import IngestionError
from .normalization import normalize_severity, normalize_timestamp

MAX_EVENTS = 50000

STAMP = r'\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:[.,]\d+)?(?:Z|[+-]\d{2}:?\d{2})?'
TEXT = re.compile(r'^\[?(?P<timestamp>' + STAMP + r')\]?\s+(?:\[?(?P<severity>TRACE|DEBUG|INFO|WARN(?:ING)?|ERROR|ERR|FATAL|CRIT(?:ICAL)?)\]?\s+)(?:(?:\[(?P<bracket_service>[^\]]+)\]|(?P<service>[\w.-]+)(?=\s*[:|-]))\s*[:|-]?\s*)?(?P<message>.*)$', re.I)
IDS = re.compile(r'\b(request[_-]?id|trace[_-]?id)\s*[=:]\s*["\']?([\w.-]+)', re.I)


def pick(obj, *names):
    for name in names:
        value = obj.get(name)
        if value is not None and value != '':
            return value
    return None


def parse_record(raw, filename, line, index, obj=None):
    limitations = []
    if isinstance(obj, dict):
        resource = obj.get('resource') if isinstance(obj.get('resource'), dict) else {}
        attrs = obj.get('attributes') if isinstance(obj.get('attributes'), dict) else {}
        timestamp = pick(obj, 'timestamp', 'time', 'ts', '@timestamp', 'Timestamp')
        severity = pick(obj, 'severity', 'level', 'severity_text', 'SeverityText')
        service = pick(obj, 'service', 'service_name', 'service.name') or pick(resource, 'service.name', 'service_name')
        message = pick(obj, 'message', 'msg', 'body', 'Body')
        if message is None:
            message = raw
            limitations.append('message_missing')
        elif not isinstance(message, str):
            message = json.dumps(message, ensure_ascii=False)
        request_id = pick(obj, 'request_id', 'requestId', 'request-id') or pick(attrs, 'request_id', 'request.id')
        trace_id = pick(obj, 'trace_id', 'traceId', 'TraceId') or pick(attrs, 'trace_id')
    else:
        match = TEXT.match(raw)
        if match:
            timestamp, severity = match.group('timestamp', 'severity')
            service = match.group('bracket_service') or match.group('service')
            message = match.group('message')
        else:
            timestamp = severity = service = None
            message = raw
            limitations.append('unrecognized_format')
        ids = {k.lower().replace('-', '_').replace('requestid', 'request_id').replace('traceid', 'trace_id'): v for k, v in IDS.findall(raw)}
        request_id, trace_id = ids.get('request_id'), ids.get('trace_id')
    if not isinstance(service, str) or not service.strip():
        service = None
    request_id, trace_id = [
        str(value).strip() if type(value) in (str, int) else None
        for value in (request_id, trace_id)
    ]
    if isinstance(timestamp, (dict, list)) or isinstance(timestamp, float) and not math.isfinite(timestamp):
        timestamp = str(timestamp)
    normalized, status = normalize_timestamp(timestamp)
    for field in (timestamp, severity, service, message, request_id, trace_id):
        if isinstance(field, str) and re.search(r'[\ud800-\udfff]', field):
            raise IngestionError('Invalid Unicode in JSON log')
    if status != 'normalized':
        limitations.append('timestamp_' + status)
    if service is None:
        limitations.append('service_missing')
    return {'event_id': f'{index}:{line}', 'timestamp': normalized, 'timestamp_original': timestamp,
            'timestamp_status': status, 'severity': normalize_severity(severity), 'service': service,
            'message': message, 'source_filename': filename, 'original_text': raw, 'line_number': line,
            'request_id': request_id, 'trace_id': trace_id, 'limitations': limitations}


def parse_file(filename, content, index, remaining=MAX_EVENTS):
    records = []

    def check_room():
        if len(records) >= remaining:
            raise IngestionError(f'Upload exceeds {MAX_EVENTS} events')

    # JSON arrays and pretty-printed objects retain each record's exact source slice and start line.
    stripped = content.lstrip()
    if stripped.startswith('['):
        try:
            # Validate the complete document before extracting original record slices.
            if not isinstance(json.loads(content), list):
                raise ValueError('not an array')
            decoder = json.JSONDecoder()
            pos = len(content) - len(stripped) + 1
            line = 1
            previous = 0
            while True:
                while pos < len(content) and content[pos].isspace(): pos += 1
                if pos < len(content) and content[pos] == ']':
                    if content[pos + 1:].strip(): raise ValueError('trailing data')
                    return records
                start = pos
                obj, pos = decoder.raw_decode(content, pos)
                line += content.count('\n', previous, start)
                previous = start
                check_room()
                event = parse_record(content[start:pos], filename, line, index, obj)
                event['event_id'] += f':{start}'
                records.append(event)
                while pos < len(content) and content[pos].isspace(): pos += 1
                if pos < len(content) and content[pos] == ',':
                    pos += 1
                    continue
                if pos >= len(content) or content[pos] != ']': raise ValueError('invalid array')
        except IngestionError:
            raise
        except ValueError:
            pass
    if stripped.startswith('{'):
        try:
            obj = json.loads(content)
            if isinstance(obj, dict):
                check_room()
                start = len(content) - len(stripped)
                return [parse_record(content[start:].rstrip(), filename, content.count('\n', 0, start) + 1, index, obj)]
        except IngestionError:
            raise
        except ValueError:
            pass
    records = []
    for number, raw in enumerate(content.splitlines(), 1):
        if not raw.strip(): continue
        try:
            obj = json.loads(raw)
        except ValueError:
            obj = None
        check_room()
        records.append(parse_record(raw, filename, number, index, obj))
    return records
