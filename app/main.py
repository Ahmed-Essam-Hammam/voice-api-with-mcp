import json
import logging
from contextlib import asynccontextmanager
from urllib.parse import quote

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from .auth import is_valid_token
from .config import get_settings
from .mcp_block import build_mcp_block
from .voice_model import build_voice_model

log = logging.getLogger("voice-api")
MAX_STREAM_BYTES = 16 * 1024 * 1024


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    if not s.token_list:
        raise RuntimeError("API_TOKENS is empty. Set at least one token.")
    app.state.voice_model = build_voice_model(s)
    app.state.mcp = build_mcp_block(s)
    yield


app = FastAPI(title="Voice <-> MCP API", version="3.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origin_list,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/v1/auth/verify")
async def verify_auth(request: Request):
    """Verify a user's API token without starting a voice session."""
    # Read the bearer token explicitly so this endpoint can return a clear auth result.
    authorization = request.headers.get("authorization", "")
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not is_valid_token(token.strip(), get_settings()):
        raise HTTPException(401, "Authentication failed", headers={"WWW-Authenticate": "Bearer"})
    return {"authenticated": True, "message": "Authentication successful"}


@app.websocket("/v1/voice/stream")
async def voice_stream(websocket: WebSocket):
    """One-turn bidirectional audio stream. First client message must authenticate."""
    await websocket.accept()
    settings = get_settings()
    try:
        auth_message = await websocket.receive_text()
        auth_data = json.loads(auth_message)
        if auth_data.get("type") != "auth" or not is_valid_token(auth_data.get("token"), settings):
            await websocket.send_json({"type": "error", "message": "Authentication failed"})
            await websocket.close(code=4401)
            return
        model = websocket.app.state.voice_model
        if not hasattr(model, "stream_turn"):
            await websocket.send_json({"type": "error", "message": "The configured voice model does not support streaming. Set VOICE_MODEL=gemini_live."})
            await websocket.close(code=1011)
            return
        await websocket.send_json({"type": "authenticated"})
        start_message = await websocket.receive_text()
        if json.loads(start_message).get("type") != "start":
            await websocket.send_json({"type": "error", "message": "Expected start event"})
            await websocket.close(code=1003)
            return

        async with websocket.app.state.mcp.connect() as mcp_connection:
            await websocket.send_json({"type": "status", "status": "listening", "message": "Listening to your voice"})
            async def receive_audio():
                total = 0
                while True:
                    message = await websocket.receive()
                    if message.get("type") == "websocket.disconnect":
                        raise WebSocketDisconnect()
                    if message.get("bytes") is not None:
                        chunk = message["bytes"]
                        total += len(chunk)
                        if total > MAX_STREAM_BYTES:
                            raise ValueError("Audio stream exceeded the size limit")
                        yield chunk
                    elif message.get("text"):
                        event = json.loads(message["text"])
                        if event.get("type") == "end":
                            break

            async def emit(event: dict):
                if event.get("type") == "audio_chunk":
                    await websocket.send_bytes(event["data"])
                else:
                    await websocket.send_json(event)

            await model.stream_turn(receive_audio(), mcp_connection, emit)
            await websocket.send_json({"type": "done"})
    except WebSocketDisconnect:
        log.info("Voice websocket disconnected")
    except Exception as exc:
        log.exception("Streaming voice turn failed")
        try:
            await websocket.send_json({"type": "error", "message": str(exc) if isinstance(exc, ValueError) else "Voice processing failed"})
            await websocket.close(code=1011)
        except Exception:
            pass
