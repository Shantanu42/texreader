"""HTTP API for texreader.

The server is a pure text transformer: LaTeX in, spoken-English segments out.
It never synthesizes audio -- the browser's Web Speech API does that -- so this
process needs no audio device, no API key, and keeps no state.
"""

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from texreader import parse_tex_segments, segments_to_text, verbalize_math_str

# An unbounded string handed to a recursive-descent parser is the one real
# abuse vector here, so cap it well above any realistic paper.
MAX_SOURCE_CHARS = 1_000_000

STATIC_DIR = Path(__file__).parent / 'static'

app = FastAPI(
    title='texreader',
    description='Turn LaTeX into natural spoken English.',
    version='1.0.0',
)


class SourceRequest(BaseModel):
    source: str = Field(..., max_length=MAX_SOURCE_CHARS,
                        description='LaTeX source, a full document or a fragment')


class MathRequest(BaseModel):
    latex: str = Field(..., max_length=MAX_SOURCE_CHARS,
                       description='A single math expression, without delimiters')


# Endpoints are declared `def`, not `async def`: parsing is CPU-bound, and
# FastAPI runs sync handlers in a threadpool instead of blocking the loop.

@app.post('/api/verbalize')
def verbalize(req: SourceRequest):
    """Convert LaTeX source into ordered spoken segments."""
    try:
        segments = parse_tex_segments(req.source)
    except Exception as e:
        raise HTTPException(status_code=422,
                            detail=f'Could not parse LaTeX: {e}')
    return {
        'segments': segments,
        'text': segments_to_text(segments),
    }


@app.post('/api/verbalize-math')
def verbalize_math(req: MathRequest):
    """Convert a single math expression into spoken English."""
    try:
        return {'text': verbalize_math_str(req.latex)}
    except Exception as e:
        raise HTTPException(status_code=422,
                            detail=f'Could not parse expression: {e}')


@app.get('/api/health')
def health():
    return {'status': 'ok'}


@app.get('/')
def index():
    return FileResponse(STATIC_DIR / 'index.html')


app.mount('/', StaticFiles(directory=STATIC_DIR), name='static')
