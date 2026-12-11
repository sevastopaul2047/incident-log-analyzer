import asyncio
import io
import os
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import UploadFile
from fastapi.testclient import TestClient

from app import app
from incident.ingestion import ingest, IngestionError, MAX_FILE_BYTES
from incident.parsing import parse_file
from incident.timeline import build_timeline

FIXTURES = Path(__file__).parent / 'fixtures'


class IncidentTests(unittest.TestCase):
    def test_workspace_sample_allowlist(self):
        client = TestClient(app)
        for name in ('database.txt', 'cascade.json', 'memory.txt', 'healthy.txt'):
            response = client.get('/samples/' + name)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.content, (FIXTURES / name).read_bytes())
        for name in ('test_incident.py', 'unknown.txt', '..%5Ctest_incident.py'):
            self.assertEqual(client.get('/samples/' + name).status_code, 404)

    def test_synthetic_incident_api(self):
        names = ['database.txt', 'cascade.json', 'memory.txt', 'healthy.txt']
        files = [('files', (name, (FIXTURES / name).read_bytes(), 'text/plain')) for name in names]
        response = TestClient(app).post('/investigate', files=files)
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body['statistics']['total_events'], 7)
        self.assertEqual(body['statistics']['by_severity'], {'ERROR': 3, 'FATAL': 1, 'INFO': 2, 'WARN': 1})
        self.assertEqual(body['statistics']['errors_by_service'], {'database': 2, 'orders': 1, 'worker': 1})
        self.assertEqual(body['statistics']['error_count'], 4)
        self.assertAlmostEqual(body['statistics']['error_frequency'], 4 / 7)
        self.assertEqual(body['repeated_errors'][0]['count'], 2)
        self.assertEqual([e['service'] for e in body['timeline']], ['database', 'orders', 'database', 'gateway', 'worker', 'gateway', 'database'])
        self.assertEqual(body['events'][2]['line_number'], 2)
        self.assertEqual(body['events'][0]['request_id'], 'req-1')
        self.assertEqual(body['events'][2]['trace_id'], 'abc123')

    def test_ingestion_validation(self):
        async def check(name, data):
            return await ingest([UploadFile(filename=name, file=io.BytesIO(data))])
        for name, data in [('bad.csv', b'x'), ('empty.log', b'  '), ('big.txt', b'x' * (MAX_FILE_BYTES + 1)), ('bad.txt', b'\xff')]:
            with self.subTest(name=name), self.assertRaises(IngestionError):
                asyncio.run(check(name, data))
        self.assertEqual(asyncio.run(check('../safe.LOG', b'ok'))[0][0], 'safe.LOG')
        with self.assertRaises(IngestionError): asyncio.run(ingest([]))

    def test_missing_ambiguous_invalid_and_order(self):
        text = '\n'.join(['2025-01-01T10:00:00 INFO svc: ambiguous', 'unrecognized',
                          '{"timestamp":"bad","severity":"WARNING","message":"x"}',
                          '2025-01-01T12:00:00+02:00 ERROR svc: first',
                          '2025-01-01T10:00:00.1Z INFO svc: second'])
        events = parse_file('a.log', text, 0)
        self.assertEqual([e['timestamp_status'] for e in events], ['timezone_ambiguous', 'missing', 'invalid', 'normalized', 'normalized'])
        self.assertEqual([e['line_number'] for e in build_timeline(events)], [4, 5, 1, 2, 3])
        self.assertEqual(events[1]['original_text'], 'unrecognized')
        self.assertIsNone(events[1]['service'])
        self.assertEqual(events[2]['severity'], 'WARN')

    def test_jsonl_and_malformed_preserved(self):
        events = parse_file('a.json', '{"message":"ok","service.name":"web"}\n{broken', 2)
        self.assertEqual(len(events), 2)
        self.assertEqual(events[0]['service'], 'web')
        self.assertIn('unrecognized_format', events[1]['limitations'])
        self.assertEqual(events[1]['original_text'], '{broken')
        array = parse_file('a.json', '[{"message":"a"},{"message":"b"}]', 0)
        self.assertNotEqual(array[0]['event_id'], array[1]['event_id'])
        malformed = parse_file('a.json', '[{"message":"a"},]', 0)
        self.assertIn('unrecognized_format', malformed[0]['limitations'])

    def test_legacy_endpoint_without_llm_call(self):
        with patch('app.analyze_logs', return_value='mock analysis'):
            response = TestClient(app).post('/analyze', files={'file': ('one.txt', b'hello', 'text/plain')})
        self.assertEqual(response.json(), {'analysis': 'mock analysis'})

    def test_health_without_api_credentials(self):
        with patch.dict(os.environ, {'OPENROUTER_API_KEY': '', 'OPENROUTER_MODEL': ''}):
            self.assertEqual(TestClient(app).get('/health').status_code, 200)


if __name__ == '__main__':
    unittest.main()
