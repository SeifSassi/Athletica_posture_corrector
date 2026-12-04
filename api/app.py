import asyncio
import base64
import io
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict

import qrcode
from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from fastapi.responses import Response as FastAPIResponse
from fastapi.responses import StreamingResponse
from fastapi.templating import Jinja2Templates

try:
    from dotenv import load_dotenv
    load_dotenv(dotenv_path=Path(__file__).resolve().parent.parent / ".env")
except ImportError:
    pass

from infrastructure.database.exercise_repository import ExerciseRepository
from api.runtime import SessionRuntimeManager
from api.schemas import SessionStartResponse, SessionStopResponse, StartSessionRequest
from services.tts_service import TTSUnavailableError, synthesize_speech_mp3


PROJECT_ROOT = Path(__file__).resolve().parent.parent

app = FastAPI(title="VirtuCoach API", version="1.0.0")
runtime = SessionRuntimeManager()
templates = Jinja2Templates(directory=str(PROJECT_ROOT / "web" / "templates"))
MIRROR_API_START_URL = os.getenv("MIRROR_API_START_URL", "").strip()
MIRROR_API_BASE_URL = os.getenv("MIRROR_API_BASE_URL", "").strip().rstrip("/")


def resolve_mirror_start_url() -> str:
    if MIRROR_API_START_URL:
        return MIRROR_API_START_URL
    if MIRROR_API_BASE_URL:
        return f"{MIRROR_API_BASE_URL}/generate"
    return ""


@app.get("/health")
def health() -> Dict[str, Any]:
    return {"ok": True, "service": "virtucoach-api"}


@app.get("/")
def index_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={"request": request},
    )


@app.get("/mirror")
def mirror_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="mirror_fastapi.html",
        context={"request": request},
    )


@app.get("/exercises")
def exercises() -> Dict[str, Any]:
    repo = ExerciseRepository()
    names = sorted(
        [
            ex["name"]
            for ex in repo.get_all_exercises()
            if ex.get("name")
            and ex.get("primary_joint")
            and isinstance(ex.get("phase_config"), dict)
        ]
    )
    current = runtime.get_stats().get("exercise")
    return {"exercises": names, "current": current}


@app.post("/session/start", response_model=SessionStartResponse)
def start_session(payload: StartSessionRequest):
    try:
        session_id = runtime.start_session(payload.model_dump())
    except ValueError as exc:
        return JSONResponse(status_code=400, content={"ok": False, "message": str(exc)})
    except RuntimeError as exc:
        message = str(exc)
        status_code = 409 if message == "A session is already running" else 502
        return JSONResponse(status_code=status_code, content={"ok": False, "message": message})
    except Exception as exc:
        return JSONResponse(status_code=500, content={"ok": False, "message": str(exc)})

    return SessionStartResponse(ok=True, session_id=session_id, message="Session started")


@app.post("/session/stop", response_model=SessionStopResponse)
def stop_session():
    try:
        final_stats = runtime.stop_session()
    except RuntimeError as exc:
        message = str(exc)
        status_code = 400 if message == "No active session" else 502
        return JSONResponse(status_code=status_code, content={"ok": False, "message": message})
    except Exception as exc:
        return JSONResponse(status_code=500, content={"ok": False, "message": str(exc)})

    return SessionStopResponse(
        ok=True,
        session_id=str(final_stats.get("session_id", "")),
        message="Session stopped",
        final_stats=final_stats,
    )


@app.get("/session/status")
def session_status() -> Dict[str, Any]:
    stats = runtime.get_stats()
    raw_status = str(stats.get("status") or "idle")

    if raw_status == "idle" and not runtime.is_active():
        return {
            "status": "idle",
            "message": "No active session",
        }

    target_sets = int(stats.get("target_sets") or 0)
    completed_sets = int(stats.get("completed_sets") or 0)
    status = raw_status
    if raw_status == "running" and target_sets > 0 and completed_sets >= target_sets:
        status = "completed"

    errors = stats.get("errors") or []
    correction = None
    if errors:
        first_error = errors[0]
        if isinstance(first_error, dict):
            correction = first_error.get("message")
        elif first_error is not None:
            correction = str(first_error)

    duration_seconds = stats.get("duration_seconds")
    if duration_seconds is None:
        started_at = getattr(runtime, "_session_started_at_monotonic", None)
        if started_at is not None:
            duration_seconds = round(max(0.0, time.monotonic() - float(started_at)), 1)
        else:
            duration_seconds = 0.0

    calories = stats.get("calories")
    if calories is None:
        calories = round(int(stats.get("reps") or 0) * 0.625, 2)

    return {
        "status": status,
        "exercise": stats.get("exercise"),
        "reps": int(stats.get("reps") or 0),
        "reps_correct": int(stats.get("reps_correct") or 0),
        "reps_incorrect": int(stats.get("reps_incorrect") or 0),
        "current_set": int(stats.get("current_set") or 0),
        "completed_sets": completed_sets,
        "phase": stats.get("phase"),
        "correction": correction,
        "is_resting": bool(stats.get("is_resting", False)),
        "rest_remaining": int(stats.get("rest_remaining") or 0),
        "calories": float(calories),
        "duration_seconds": float(duration_seconds),
    }


@app.get("/stats")
def stats() -> Dict[str, Any]:
    return runtime.get_stats()


@app.post("/tts")
def text_to_speech(payload: Dict[str, Any]):
    message = str(payload.get("text") or "").strip()

    try:
        audio_bytes = synthesize_speech_mp3(message, lang="fr", slow=False)
    except ValueError as exc:
        return JSONResponse(status_code=400, content={"ok": False, "message": str(exc)})
    except TTSUnavailableError as exc:
        return JSONResponse(status_code=503, content={"ok": False, "message": str(exc)})
    except Exception as exc:
        return JSONResponse(
            status_code=502,
            content={"ok": False, "message": f"TTS generation failed: {exc}"},
        )

    return FastAPIResponse(
        content=audio_bytes,
        media_type="audio/mpeg",
        headers={"Cache-Control": "public, max-age=86400"},
    )


@app.websocket("/ws/stats")
async def ws_stats(websocket: WebSocket):
    await websocket.accept()
    try:
        while True:
            await websocket.send_json(runtime.get_stats())
            await asyncio.sleep(0.3)
    except WebSocketDisconnect:
        return
    except Exception:
        await websocket.close()


@app.get("/video_feed")
def video_feed():
    def frame_stream():
        while True:
            frame = runtime.get_latest_frame_jpeg()
            if frame is None:
                time.sleep(0.08)
                continue
            yield (
                b"--frame\r\n"
                b"Content-Type: image/jpeg\r\n\r\n" + frame + b"\r\n"
            )

    return StreamingResponse(
        frame_stream(),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )


@app.post("/generate_qrcode_mirror")
def generate_qrcode_mirror(request: Request):
    request_source = request.headers.get("X-QR-Request-Source", "").strip().lower()
    if request_source != "manual-button":
        return JSONResponse(
            status_code=403,
            content={"error": "QR generation is allowed only from the Generate Mirror QR button"},
        )

    mirror_url = resolve_mirror_start_url()
    if not mirror_url:
        return JSONResponse(
            status_code=500,
            content={
                "error": "Configure MIRROR_API_START_URL or MIRROR_API_BASE_URL in .env"
            },
        )

    req = urllib.request.Request(
        mirror_url,
        data=b"{}",
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=8) as response:
            raw = response.read().decode("utf-8")
            payload = json.loads(raw) if raw else {}
    except urllib.error.URLError as exc:
        return JSONResponse(status_code=502, content={"error": f"Mirror API unreachable: {exc}"})
    except json.JSONDecodeError:
        return JSONResponse(status_code=502, content={"error": "Mirror API returned invalid JSON"})

    session_id = str(payload.get("sessionId") or "").strip()
    if not session_id:
        return JSONResponse(
            status_code=502,
            content={"error": "Mirror API did not return sessionId", "payload": payload},
        )

    qr = qrcode.QRCode(version=1, box_size=5, border=2)
    qr.add_data(session_id)
    qr.make(fit=True)

    img = qr.make_image(fill_color="black", back_color="white")
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    encoded = base64.b64encode(buffer.getvalue()).decode("utf-8")

    return {
        "ok": True,
        "sessionId": session_id,
        "text": session_id,
        "qr_data_url": f"data:image/png;base64,{encoded}",
    }
