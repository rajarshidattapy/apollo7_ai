"""Audio pipeline API + test UI.

Run from GenAI_Microservice/audio:  python -m uvicorn api:app --port 8002 --reload
Open http://localhost:8002
"""

import traceback
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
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
    project_id: str = "default"  # scopes the cloned-voice map (prd.md §3.3)
    # the scene /api/audio/analyze returned, handed back so the cast the user recorded
    # against is the cast that gets rendered. Omit it and the script is re-extracted.
    scene: dict | None = None


class AnalyzeRequest(BaseModel):
    script: str = Field(..., min_length=1, max_length=400_000)
    project_id: str = "default"


@app.get("/api/audio/health")
def health():
    return {
        "eleven_labs_key": bool(pipeline.EL_KEY),
        "openai_key": bool(pipeline.OPENAI_KEY),
        "eleven_model": pipeline.EL_MODEL,
        "openai_model": pipeline.OPENAI_MODEL,
        "voice_cloning": True,  # IVC; PVC needs a higher plan tier and much more audio
    }


@app.post("/api/audio/analyze")
def analyze(req: AnalyzeRequest):
    """Scene + cast, no audio — so voices can be recorded before any TTS is billed."""
    try:
        return pipeline.analyze(req.script, project=req.project_id)
    except Exception as exc:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"{type(exc).__name__}: {exc}") from exc


@app.post("/api/audio/render")
def render(req: RenderRequest):
    try:
        return pipeline.render_script(
            req.script, music=req.music, project=req.project_id, scene=req.scene
        )
    except Exception as exc:
        traceback.print_exc()  # full cause in the server terminal, one line in the browser
        raise HTTPException(status_code=500, detail=f"{type(exc).__name__}: {exc}") from exc


@app.get("/api/voices/{project_id}")
def voices(project_id: str):
    """This project's character_voice_map (prd.md §3.3)."""
    return pipeline.voice_map(project_id)


@app.post("/api/voices/clone")
async def clone(
    project_id: str = Form("default"),
    character_name: str = Form(...),
    consent: bool = Form(False),
    audio: UploadFile = File(...),
):
    """User recording -> IVC clone, locked to this character for this project.

    Consent is a required field, never a default: no consent, no upload to ElevenLabs.
    """
    if not consent:
        raise HTTPException(400, "consent is required before a voice can be cloned")
    data = await audio.read()
    try:
        return pipeline.clone_voice(project_id, character_name, data, audio.filename or "sample.webm")
    except ValueError as exc:  # sample too short — a user error, not a server fault
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        traceback.print_exc()
        raise HTTPException(status_code=502, detail=f"{type(exc).__name__}: {exc}") from exc


@app.delete("/api/voices/{project_id}/{character_name}")
def unclone(project_id: str, character_name: str):
    """Forget the clone and fall back to a library match on the next render."""
    return pipeline.forget_voice(project_id, character_name)


@app.get("/")
def index():
    return FileResponse(BASE / "index.html")
