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

Open http://localhost:8000 for the investigation workspace or http://localhost:8000/docs for the API. No key is needed for the workspace, `/investigate` or `/health`. The original `/analyze` API remains available separately.

## Interactive workspace

Choose a sample or add UTF-8 files, adjust the window and press **Analyze Logs**. The six examples combine four synthetic fixtures. The new `GET /samples/{name}` endpoint serves only `database.txt`, `cascade.json`, `memory.txt` and `healthy.txt`. All examples run through the normal investigation pipeline.

Select chart bars, groups or relationship pairs to narrow the explorer. Open an event ID for original text and metadata. The explorer renders 20 rows per page. The diagram shows up to eight connected services at a time. Use the relationship selector for the complete returned list. The time chart uses millisecond bins and excludes uncertain times.

**Generate AI Diagnosis** explicitly resends the same files in order to FastAPI. Only selected redacted evidence goes to OpenRouter. A reset or change of inputs clears the local results and cancels pending browser requests. It cannot retract evidence already transmitted.

FastAPI serves `index.html` and the `static/` directory. The interface uses native JavaScript modules, CSS charts and SVG. [DM Sans](https://github.com/google/fonts/tree/main/ofl/dmsans) is served locally under the [SIL Open Font License](static/OFL.txt) with system font fallbacks. No JavaScript build or external frontend service is required.

## API

`POST /investigate` accepts multipart form data with one or more files under the repeated field name `files`. For example:

```powershell
curl.exe -X POST http://localhost:8000/investigate -F "files=@tests/fixtures/database.txt" -F "files=@tests/fixtures/cascade.json"
```

Accepted extensions are `.txt`, `.log`, and `.json`, case-insensitively. Files must be nonempty UTF-8, at most 5 MiB each, 20 MiB total and 20 files per request. Invalid uploads return HTTP 400 with an `error` field. Results contain `events` in source order, `timeline`, `statistics` (including `by_severity`, `by_service`, error count, proportion and errors by service), and `repeated_errors` with counts and event IDs. Event IDs identify records within a response, not across uploads. File names are preserved as basenames. Original event text and 1-based starting line numbers are included; files are not saved by the application.

`POST /analyze` retains the original form field `file` and response `{ "analysis": "..." }` for the existing `.txt` UI and OpenRouter integration. `GET /health` reports configuration presence without exposing credentials.

## Workspace API

Keep the original files in the browser and send repeated multipart `files` fields in the **same order** to each endpoint. Both accept the same optional integer query parameter `window` (seconds, 1–3600, default 30). The server recomputes analysis from the upload. It stores no incident session and accepts no client-supplied prompt, model, event IDs or analysis as evidence. IDs use the zero-based upload index and starting line, plus a character offset for array elements. Invalidate old results if the files or order change. Requests are capped at 50,000 events. Invalid uploads return 400. Missing fields and invalid query parameters return 422.

1. Call `POST /investigate` for local results. Index `events` by `event_id`. The Phase 1 response adds `relationships`, an array of objects with two `event_ids`, corresponding `services`, nullable elapsed `seconds`, `type` (shared_identifier or possible_sequence), `strength` (strong or heuristic), `signals` and `explanation`.
2. Only after explicit user action, call `POST /diagnose` with the same files and window. A completed operation returns HTTP 200. Inspect `status` before displaying results. On `unavailable`, `diagnosis` is null and `error` and `message` explain the failure. Keep local results visible. Examples include `rate_limited`, `authentication_failed`, `model_unavailable`, `timeout`, `invalid_response` and `incomplete_response`. Never automatically retry.
3. On `ok`, display `diagnosis` separately from deterministic findings. Resolve each citation via the local index. Treat generated text as untrusted. The exact validation schema is available from `incident.diagnosis.Diagnosis.model_json_schema()`.

| Response field | Contract |
| --- | --- |
| requested_model, actual_model | Verified requested ID and returned ID when available, otherwise null |
| usage | Provider-reported prompt_tokens, completion_tokens and total_tokens when available, otherwise null |
| evidence | Nullable metadata with total_events, selected_events, selected_event_ids, omitted_events, grouped_events (subset of omissions represented by a group), estimated_evidence_tokens, estimated_input_tokens, context_window, input_limit, output_limit and format |
| diagnosis.conclusion | no_significant_incident, insufficient_evidence or possible_causes |
| diagnosis.summary | Text |
| diagnosis.observed_facts, possible_causes, propagation, alternatives | Arrays of objects containing statement and nonempty event_ids. Each ID must be in selected_event_ids. Only the possible_causes conclusion has a nonempty possible_causes list |
| diagnosis.uncertainties, investigation_steps, remediation_steps | Arrays of text |

## Correlation and evidence

`incident/routes.py` runs parsing, analysis and synchronous provider work in worker threads. `correlation.py` scans timestamp-ordered WARN, ERROR and FATAL events with known distinct services. It looks up the four latest records per trace, request, normalized message and service reference. It checks up to eight mentioned names in the first 1,024 message characters. Up to 200 links are returned, with shared identifiers first. A common ID permits a link even with unknown times, with no ordering claim. Comparable times must fit the window. A heuristic link requires both temporal proximity and a service mention or matching normalized pattern. Repetition and ordering add context. Time alone never links failures. Identifiers can be reused, common words may look like service names and busy streams can evict relevant candidates. These labels imply neither probabilities nor causation.

`evidence.py` groups by service, severity and normalized message after removing common correlation tags. Groups include frequency and first/last known UTC time. It reserves space for rare failures, early warnings, frequent and first errors, then adds linked pairs, nearby timeline neighbors within 60 seconds and additional representatives. A pair is included only with both endpoints. Distribution tables keep 12 leading labels and a remainder count. Limitations are counted across all events. Selection can miss a critical outlier or merge unrelated messages. Group counts on multiple linked representatives describe the same group and should not be added together.

## Optional free model configuration and privacy

Set `OPENROUTER_API_KEY` locally and optionally set `OPENROUTER_MODEL` to `openrouter/free` (default, variable routing) or a specific catalog ID ending in `:free` for comparisons. Never commit credentials. See the [free router](https://openrouter.ai/openrouter/free), [free collection](https://openrouter.ai/collections/free-models) and [model catalog](https://openrouter.ai/docs/api/api-reference/models/get-models). Availability can change. `openrouter.py` caches public metadata for five minutes per process. Missing pricing, nonzero prices, missing context or unsupported output controls fail closed. The request sets zero prompt and completion price ceilings and [requires parameter support](https://openrouter.ai/docs/guides/routing/provider-selection). No paid fallback or plugins are requested.

The old per-chunk LangChain loop could send raw text repeatedly and lacked these controls. Both AI routes now share one direct HTTPX completion request to control routing, retries and response metadata. Only catalog GET retries once on 502–504. HTTP timeouts are 8 seconds for metadata and 45 seconds for completion per network operation. `diagnosis.py` prefers [native JSON schema](https://openrouter.ai/docs/guides/features/structured-outputs), otherwise JSON object mode or a schema in the system prompt. Pydantic validates every result. Incomplete responses and invalid citations are rejected. Valid references do not establish factual support.

The evidence target is 3,000–6,000 estimated tokens for substantial incidents. Small incidents need no padding. Defaults for `DIAGNOSIS_EVIDENCE_TOKENS`, `DIAGNOSIS_INPUT_TOKENS` and `DIAGNOSIS_OUTPUT_TOKENS` are 6000, 8000 and 4096. The offline estimate charges one token per three ASCII bytes and one per non-ASCII byte, plus 64 for framing on the complete serialized request. Selection shrinks by whole records when necessary. Output is capped by the advertised maximum when present and one third of context. Input reserves output plus at least 10% of context or 256 tokens. A routed model's actual limits can differ. Estimates can be wrong and generation can exhaust the cap.

For repeatable synthetic evaluations, set these PowerShell variables before starting FastAPI with your existing credential.

```powershell
$env:OPENROUTER_MODEL = 'meta/muse-ember-1.1:free'
$env:DIAGNOSIS_OUTPUT_TOKENS = '4096'
```

[Muse Ember 1.1](https://openrouter.ai/meta/muse-ember-1.1:free) advertised zero prompt and completion prices, strict schema generation support, 1,048,576 context tokens and a top-provider output limit of 524,288 at verification. The client requests [low reasoning effort](https://openrouter.ai/docs/guides/best-practices/reasoning-tokens) only when both `reasoning` and `reasoning_effort` are listed. Reasoning can consume completion budget before the visible JSON is complete. Low effort is a preference, not a token guarantee. The router default remains available.

`privacy.py` masks common credential, connection, contact and ID patterns before clipping messages to 384 characters and labels to 64 or fewer. Only selected fields leave the application. Raw line fields, filenames, request IDs and trace ID fields are excluded. Free text can still contain private information. Heuristics cannot guarantee complete redaction. Review logs before opting in. Original local API results remain sensitive. The system prompt treats the entire user message as untrusted data. Injection resistance is imperfect. No tools are supplied and no recommendation is executed.

## Parsing and limitations

Recognized plain text begins with an ISO-style date and time followed by a severity, an optional `[service]` or `service:` label, and a message. JSON objects, JSON arrays of records, and JSON Lines support common timestamp, severity, message, service, request ID and trace ID field names, including selected OpenTelemetry-style fields. This is a useful subset, not a complete OpenTelemetry, syslog, or arbitrary JSON implementation. Unsupported or malformed lines are retained with `unrecognized_format`; unknown fields remain available in `original_text`. Multiline plain-text stack traces are separate entries. Empty lines are skipped. Missing and invalid timestamps are flagged; offset-free timestamps are flagged `timezone_ambiguous` and never assumed to be UTC. The timeline places valid offset-aware timestamps first in UTC order, then all other events in input order; their relative chronology is unknown. Missing services remain null. Numeric timestamps and nested vendor-specific schemas are not interpreted.

`ERROR` and `FATAL` (including normalized `CRITICAL`) count as errors. Repetition is a heuristic: messages are lowercased, whitespace collapsed, and standalone numbers and UUIDs replaced; patterns appearing more than once are reported. It may group unrelated messages or miss related ones. `UNKNOWN` in statistics is a display bucket for missing severity or service.

The design was informed by the [OpenTelemetry logs data model](https://opentelemetry.io/docs/specs/otel/logs/data-model/) and [RFC 5424](https://www.rfc-editor.org/rfc/rfc5424.html); it does not claim full compliance with either.

## Tests and expected outcomes

```powershell
python -m unittest discover -s tests -v
```

The synthetic fixtures cover database connection failure, cascading failures, memory exhaustion, and healthy operation. Combined, they produce seven events: three ERROR, one FATAL, one WARN, and two INFO; four errors overall; and one repeated database connection pattern with two occurrences. Tests use a mock for the legacy LLM call and do not contact paid services.

Phase 2A verification passed 20 offline tests including the six Phase 1 tests. A fresh Uvicorn process returned HTTP 200 for health and OpenAPI. The four fixtures in database, cascade, memory, healthy order yielded four shared-ID links and one heuristic link. All seven events fit (903 estimated evidence tokens, 1,933 estimated input tokens). The 10,003-event test selected four representatives, grouping 9,999 duplicates in 370 estimated evidence tokens under a 900-token budget.

The initial openrouter/free request returned nvidia/nemotron-3.5-super-vl:free with 1,133 prompt and 2,000 completion tokens. It reached the configured cap without a normal stop. Its exact finish reason and reasoning usage were unavailable.

Follow-up verification passed 22 offline tests. Two synthetic Muse Ember requests returned valid JSON and stopped normally. The first omitted investigation steps. After explicit guidance, the second supplied specific checks and separated the worker failure from the plausible database → orders → gateway chain. It used 1,530 prompt and 1,503 completion tokens (667 reasoning), with 7.528 seconds spent on the completion request. Verify timing against the timeline. One generated propagation statement incorrectly placed both database failures before the orders error, which actually occurred between them. Valid IDs alone cannot establish correct chronology.

## Acknowledgements and license

This project builds on [manishmshiva/loganalyzer](https://github.com/manishmshiva/loganalyzer) and Manish Shivanandhan's [LogAnalyzer tutorial](https://www.freecodecamp.org/news/how-to-build-and-deploy-a-loganalyzer-agent-using-langchain/). The inherited application, frontend, sample, dependencies, and LLM workflow originate from that repository; the OpenRouter adaptation was already present in the local prototype. The `incident` modules, deterministic investigation API, synthetic fixtures and tests are capstone extensions.

The upstream README declares MIT, but the upstream checkout and visible repository do not include a separate license file or copyright notice. No copyright holder or year has been invented. The full MIT permission and warranty text is included in [LICENSE](LICENSE); original notices are retained. Attribution is not a substitute for a missing copyright notice.
