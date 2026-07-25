"""Audio pipeline API + test UI.

Run from GenAI_Microservice/audio:  python -m uvicorn api:app --port 8002 --reload
Open http://localhost:8002
"""

import traceback
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import pipeline

BASE = Path(__file__).parent
app = FastAPI(title="OrpheusAI Script-to-Audio")
# dev tool: index.html is often opened from Live Server / another port
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
app.mount("/out", StaticFiles(directory=pipeline.OUT), name="out")


class RenderRequest(BaseModel):
    # Structured screenplay JSON is far bigger than the prose it represents
    script: str = Field(..., min_length=1, max_length=400_000)
    music: bool = True


@app.get("/api/audio/health")
def health():
    return {
        "eleven_labs_key": bool(pipeline.EL_KEY),
        "openai_key": bool(pipeline.OPENAI_KEY),
        "eleven_model": pipeline.EL_MODEL,
        "openai_model": pipeline.OPENAI_MODEL,
    }


@app.post("/api/audio/render")
def render(req: RenderRequest):
    try:
        return pipeline.render_script(req.script, music=req.music)
    except Exception as exc:
        traceback.print_exc()  # full cause in the server terminal, one line in the browser
        raise HTTPException(status_code=500, detail=f"{type(exc).__name__}: {exc}") from exc


@app.get("/")
def index():
    return FileResponse(BASE / "index.html")
