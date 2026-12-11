from pathlib import PurePosixPath

MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_FILES = 20
MAX_TOTAL_BYTES = 20 * 1024 * 1024
EXTENSIONS = {'.txt', '.log', '.json'}


class IngestionError(ValueError):
    pass


async def ingest(files):
    if not files or len(files) > MAX_FILES:
        raise IngestionError(f'Provide between 1 and {MAX_FILES} files')
    result, total = [], 0
    for file in files:
        name = PurePosixPath((file.filename or '').replace('\\', '/')).name
        if not name or PurePosixPath(name).suffix.lower() not in EXTENSIONS:
            raise IngestionError(f'Unsupported file type: {name or "(unnamed)"}')
        data = await file.read(MAX_FILE_BYTES + 1)
        if len(data) > MAX_FILE_BYTES:
            raise IngestionError(f'{name} exceeds the {MAX_FILE_BYTES} byte file limit')
        total += len(data)
        if total > MAX_TOTAL_BYTES:
            raise IngestionError(f'Uploads exceed the {MAX_TOTAL_BYTES} byte total limit')
        try:
            content = data.decode('utf-8-sig')
        except UnicodeDecodeError:
            raise IngestionError(f'{name} is not valid UTF-8')
        if not content.strip():
            raise IngestionError(f'{name} is empty')
        result.append((name, content))
    return result
