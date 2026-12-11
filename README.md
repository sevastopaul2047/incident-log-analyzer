# LogAnalyzer: multi-service incident investigation

A FastAPI modular monolith that parses uploaded logs into structured events, a timeline, service and severity statistics, and repeated error patterns. The existing single-file OpenRouter analysis remains available separately; deterministic investigation does not use an LLM or require an API key.

## Setup and run

Python 3.10 or later is required. From the repository root on Windows PowerShell:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python app.py
```

Open http://localhost:8000 for the inherited single-file interface, or http://localhost:8000/docs for the API. Alternatively run `uvicorn app:app --host 0.0.0.0 --port 8000`. To use the existing AI analysis only, create a local `.env` containing `OPENROUTER_API_KEY` and `OPENROUTER_MODEL`. That route can incur provider charges. Never commit credentials. No key is needed for `/investigate` or `/health`.

## API

`POST /investigate` accepts multipart form data with one or more files under the repeated field name `files`. For example:

```powershell
curl.exe -X POST http://localhost:8000/investigate -F "files=@tests/fixtures/database.txt" -F "files=@tests/fixtures/cascade.json"
```

Accepted extensions are `.txt`, `.log`, and `.json`, case-insensitively. Files must be nonempty UTF-8, at most 5 MiB each, 20 MiB total and 20 files per request. Invalid uploads return HTTP 400 with an `error` field. Results contain `events` in source order, `timeline`, `statistics` (including `by_severity`, `by_service`, error count, proportion and errors by service), and `repeated_errors` with counts and event IDs. Event IDs identify records within a response, not across uploads. File names are preserved as basenames. Original event text and 1-based starting line numbers are included; files are not saved by the application.

`POST /analyze` retains the original form field `file` and response `{ "analysis": "..." }` for the existing `.txt` UI and OpenRouter integration. `GET /health` reports configuration presence without exposing credentials.

## Parsing and limitations

Recognized plain text begins with an ISO-style date and time followed by a severity, an optional `[service]` or `service:` label, and a message. JSON objects, JSON arrays of records, and JSON Lines support common timestamp, severity, message, service, request ID and trace ID field names, including selected OpenTelemetry-style fields. This is a useful subset, not a complete OpenTelemetry, syslog, or arbitrary JSON implementation. Unsupported or malformed lines are retained with `unrecognized_format`; unknown fields remain available in `original_text`. Multiline plain-text stack traces are separate entries. Empty lines are skipped. Missing and invalid timestamps are flagged; offset-free timestamps are flagged `timezone_ambiguous` and never assumed to be UTC. The timeline places valid offset-aware timestamps first in UTC order, then all other events in input order; their relative chronology is unknown. Missing services remain null. Numeric timestamps and nested vendor-specific schemas are not interpreted.

`ERROR` and `FATAL` (including normalized `CRITICAL`) count as errors. Repetition is a heuristic: messages are lowercased, whitespace collapsed, and standalone numbers and UUIDs replaced; patterns appearing more than once are reported. It may group unrelated messages or miss related ones. `UNKNOWN` in statistics is a display bucket for missing severity or service.

The design was informed by the [OpenTelemetry logs data model](https://opentelemetry.io/docs/specs/otel/logs/data-model/) and [RFC 5424](https://www.rfc-editor.org/rfc/rfc5424.html); it does not claim full compliance with either.

## Tests and expected outcomes

```powershell
python -m unittest discover -s tests -v
```

The synthetic fixtures cover database connection failure, cascading failures, memory exhaustion, and healthy operation. Combined, they produce seven events: three ERROR, one FATAL, one WARN, and two INFO; four errors overall; and one repeated database connection pattern with two occurrences. Tests use a mock for the legacy LLM call and do not contact paid services.

## Acknowledgements and license

This project builds on [manishmshiva/loganalyzer](https://github.com/manishmshiva/loganalyzer) and Manish Shivanandhan's [LogAnalyzer tutorial](https://www.freecodecamp.org/news/how-to-build-and-deploy-a-loganalyzer-agent-using-langchain/). The inherited application, frontend, sample, dependencies, and LLM workflow originate from that repository; the OpenRouter adaptation was already present in the local prototype. The `incident` modules, deterministic investigation API, synthetic fixtures and tests are capstone extensions.

The upstream README declares MIT, but the upstream checkout and visible repository do not include a separate license file or copyright notice. No copyright holder or year has been invented. The full MIT permission and warranty text is included in [LICENSE](LICENSE); original notices are retained. Attribution is not a substitute for a missing copyright notice.
