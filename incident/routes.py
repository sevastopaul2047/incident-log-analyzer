from fastapi import APIRouter, File, UploadFile
from fastapi.responses import JSONResponse

from .ingestion import IngestionError, ingest
from .parsing import parse_file
from .patterns import repeated_errors
from .statistics import statistics
from .timeline import build_timeline

router = APIRouter()


@router.post('/investigate')
async def investigate(files: list[UploadFile] = File(...)):
    try:
        uploads = await ingest(files)
    except IngestionError as exc:
        return JSONResponse(status_code=400, content={'error': str(exc)})
    events = []
    for index, (name, content) in enumerate(uploads):
        events.extend(parse_file(name, content, index))
    return {'events': events, 'timeline': build_timeline(events), 'statistics': statistics(events),
            'repeated_errors': repeated_errors(events)}
