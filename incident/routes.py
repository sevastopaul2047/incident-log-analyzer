import asyncio

from fastapi import Query, APIRouter, File, UploadFile
from fastapi.responses import JSONResponse

from .correlation import correlate
from .openrouter import diagnose
from .ingestion import IngestionError, ingest
from .parsing import MAX_EVENTS, parse_file
from .patterns import repeated_errors
from .statistics import statistics
from .timeline import build_timeline

router = APIRouter()


def analyze(uploads, window=30):
    events = []
    for index, (name, content) in enumerate(uploads):
        try:
            records = parse_file(name, content, index, MAX_EVENTS - len(events))
        except RecursionError:
            raise IngestionError('JSON nesting too deep')
        events.extend(records)
    timeline = build_timeline(events)
    return {'events': events, 'timeline': timeline, 'statistics': statistics(events),
            'repeated_errors': repeated_errors(events), 'relationships': correlate(timeline, window)}


async def run(files, window, with_diagnosis):
    try:
        uploads = await ingest(files)
        report = await asyncio.to_thread(analyze, uploads, window)
    except IngestionError as exc:
        return JSONResponse(status_code=400, content={'error': str(exc)})
    if with_diagnosis:
        return await asyncio.to_thread(diagnose, report)
    return report


@router.post('/investigate')
async def investigate(files: list[UploadFile] = File(...), window: int = Query(30, ge=1, le=3600)):
    return await run(files, window, False)


@router.post('/diagnose')
async def diagnosis(files: list[UploadFile] = File(...), window: int = Query(30, ge=1, le=3600)):
    return await run(files, window, True)
