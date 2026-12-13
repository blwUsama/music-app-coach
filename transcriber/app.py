"""Transcriber sidecar: audio in, melody notes out (Spotify Basic Pitch).

Only the .NET API calls this service; browsers never do.
Run:  .venv/Scripts/python -m uvicorn app:app --host 127.0.0.1 --port 5090
"""

import os

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")  # silence TensorFlow start-up noise

import importlib.util
import json
import logging
import tempfile
import time
from datetime import datetime
from contextlib import asynccontextmanager
from pathlib import Path

import soundfile
from fastapi import FastAPI, Form, HTTPException, UploadFile

import pipeline
from cleanup import to_played

log = logging.getLogger("transcriber")

MAX_BYTES = 20 * 1024 * 1024
MAX_SECONDS = 60
SUPPORTED = {".wav", ".mp3", ".ogg", ".flac"}

# Set to a folder to keep every take and its notes there, for tuning with
# tools/compare_take.py. Off unless set (scripts/dev.ps1 sets it to takes/inbox).
KEEP_DIR = os.environ.get("TRANSCRIBER_KEEP_DIR")

# Which pipeline answers requests that don't name one (pipeline.ENGINES).
DEFAULT_ENGINE = os.environ.get("TRANSCRIBER_ENGINE", pipeline.PYIN)
# pyin's tuning correction: one offset per take ("global") or following the singer's
# drift ("follow"), until annotated takes show which is right for real voices.
DEFAULT_TUNING = os.environ.get("TRANSCRIBER_TUNING", pipeline.Settings.tuning)
TUNINGS = ("global", "follow")

_model = None


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Load the model once at start-up so the first request isn't slow.
    global _model
    from basic_pitch import ICASSP_2022_MODEL_PATH
    from basic_pitch.inference import Model

    started = time.perf_counter()
    _model = Model(ICASSP_2022_MODEL_PATH)
    log.warning("Basic Pitch model loaded in %.1f s", time.perf_counter() - started)

    # The first prediction is ~20 s slower (TensorFlow builds its graph). Pay that now,
    # not in front of the jury.
    started = time.perf_counter()
    _warm_up()
    log.warning("Warm-up transcription done in %.1f s", time.perf_counter() - started)
    yield


def _warm_up() -> None:
    import numpy as np
    from basic_pitch.inference import predict

    t = np.arange(22050) / 22050
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "warmup.wav"
        soundfile.write(str(path), 0.3 * np.sin(2 * np.pi * 440 * t), 22050)
        predict(str(path), _model)


app = FastAPI(title="Hackstage transcriber", lifespan=lifespan)


@app.get("/health")
def health():
    return {"status": "ok", "model": _model is not None, "defaultEngine": DEFAULT_ENGINE, "defaultTuning": DEFAULT_TUNING}


@app.post("/transcribe")
async def transcribe(
    file: UploadFile,
    monophonic: bool = Form(True),
    min_note_ms: float = Form(pipeline.Settings.min_note_ms),
    engine: str = Form(DEFAULT_ENGINE),
    mode: str = Form("auto"),
    tuning: str = Form(DEFAULT_TUNING),
):
    if tuning not in TUNINGS:
        raise HTTPException(400, f"Unknown tuning '{tuning}'. Use one of: {', '.join(TUNINGS)}.")
    if engine not in pipeline.ENGINES:
        raise HTTPException(400, f"Unknown engine '{engine}'. Use one of: {', '.join(pipeline.ENGINES)}.")
    if engine == pipeline.CREPE and importlib.util.find_spec("torchcrepe") is None:
        raise HTTPException(400, "The crepe engine needs torchcrepe: pip install -r requirements-crepe.txt.")
    import modes

    if mode.lower() not in modes.ALIASES:
        raise HTTPException(400, f"Unknown mode '{mode}'. Use one of: {', '.join(sorted(modes.ALIASES))}.")
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in SUPPORTED:
        raise HTTPException(400, f"Unsupported audio type '{suffix or '?'}'. Send WAV, MP3, OGG or FLAC "
                                 "(browsers: convert MediaRecorder output to WAV first).")

    data = await file.read()
    if len(data) > MAX_BYTES:
        raise HTTPException(400, "Audio files must be at most 20 MB.")

    # Basic Pitch reads from a path, so stage the upload in a temp file.
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / f"take{suffix}"
        path.write_bytes(data)

        try:
            duration = soundfile.info(str(path)).duration
        except Exception:
            raise HTTPException(400, "That file isn't readable audio.")
        if duration > MAX_SECONDS:
            raise HTTPException(400, f"Recordings must be at most {MAX_SECONDS} seconds.")

        started = time.perf_counter()
        settings = pipeline.Settings(min_note_ms=min_note_ms, engine=engine, mode=mode, tuning=tuning)
        transcription = pipeline.transcribe(str(path), _model, duration, settings, monophonic=monophonic)
        log.warning("Transcribed %.1f s of audio in %.1f s (%s)",
                    duration, time.perf_counter() - started, transcription.method)

    result = {"played": to_played(transcription.notes), "durationSeconds": round(duration, 3)}
    if transcription.tuning_offset_cents is not None:
        result["tuningOffsetCents"] = round(transcription.tuning_offset_cents, 1)
    if KEEP_DIR:
        _keep(data, suffix, result)
    return result


def _keep(audio: bytes, suffix: str, result: dict) -> None:
    """Saves a take as <time>.wav plus <time>.json (its notes). Never fails the request."""
    try:
        folder = Path(KEEP_DIR)
        folder.mkdir(parents=True, exist_ok=True)
        stem = datetime.now().strftime("%Y%m%d-%H%M%S-%f")[:-3]
        (folder / f"{stem}{suffix}").write_bytes(audio)
        (folder / f"{stem}.json").write_text(json.dumps(result), encoding="utf-8")
        log.warning("Kept take as %s", folder / f"{stem}{suffix}")
    except OSError as error:
        log.warning("Couldn't keep take: %s", error)
