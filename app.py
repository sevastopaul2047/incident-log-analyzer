import asyncio
import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from incident.ingestion import IngestionError, ingest
from incident.openrouter import diagnose
from incident.routes import analyze, router as incident_router

load_dotenv()
app = FastAPI(title="Log Analyzer Agent")
app.include_router(incident_router)
ROOT = Path(__file__).resolve().parent
app.mount('/static', StaticFiles(directory=ROOT / 'static'), name='static')
SAMPLES = {'database.txt', 'cascade.json', 'memory.txt', 'healthy.txt'}


@app.get('/samples/{name}', response_class=FileResponse)
async def sample(name: str):
    if name not in SAMPLES:
        raise HTTPException(status_code=404)
    return FileResponse(ROOT / 'tests' / 'fixtures' / name, media_type='text/plain')


@app.get('/license', include_in_schema=False)
async def license_text():
    return FileResponse(ROOT / 'LICENSE', media_type='text/plain')


def analyze_logs(log_text: str):
    """Keep the legacy Markdown contract with the same free-only diagnosis path."""
    result = diagnose(analyze([('upload.txt', log_text)]))
    if not result['diagnosis']:
        raise RuntimeError(result['error'])
    diagnosis = result['diagnosis']
    lines = [diagnosis['summary']]
    for field, entries in diagnosis.items():
        if isinstance(entries, list) and entries:
            lines.append('### ' + field.replace('_', ' ').title())
            for entry in entries:
                lines.append('- ' + (entry['statement'] if isinstance(entry, dict) else entry))
    return '\n'.join(lines)


@app.get("/", response_class=HTMLResponse)
async def root():
    """Serve the main HTML page"""
    with (ROOT / "index.html").open(encoding="utf-8") as f:
        return f.read()


@app.post("/analyze")
async def analyze_log_file(file: UploadFile = File(...)):
    """Analyze uploaded log file"""
    if not file.filename.endswith(".txt"):
        return JSONResponse(
            status_code=400,
            content={"error": "Only .txt log files are supported"}
        )

    try:
        [(_, log_text)] = await ingest([file])
        return {"analysis": await asyncio.to_thread(analyze_logs, log_text)}
    except IngestionError as exc:
        return JSONResponse(status_code=400, content={"error": str(exc)})
    except RuntimeError:
        return JSONResponse(status_code=503, content={"error": "Diagnosis unavailable"})


@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "openrouter_api_key_configured": bool(
            os.getenv("OPENROUTER_API_KEY")
        ),
        "openrouter_model_configured": bool(
            os.getenv("OPENROUTER_MODEL")
        )
    }


if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)
