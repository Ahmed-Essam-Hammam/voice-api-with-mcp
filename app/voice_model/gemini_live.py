import asyncio
import logging

from google import genai
from google.genai import types

from ..audio import LIVE_INPUT_RATE, LIVE_OUTPUT_RATE, pcm_to_wav
from ..config import Settings
from ..mcp_block import MCPConnection, ToolSpec
from .base import AudioResult, ToolCallRecord, VoiceModel, VoiceTurn

log = logging.getLogger("voice-api.gemini")

_CHUNK_BYTES = 6400  # 200 ms of 16 kHz PCM16
_ALLOWED_SCHEMA_KEYS = {"type", "description", "enum", "properties", "required", "items", "format", "nullable"}


def to_gemini_schema(schema: dict) -> dict:
    """Reduce a JSON Schema (as MCP servers emit it) to the OpenAPI subset Gemini accepts."""
    if not isinstance(schema, dict):
        return {}
    schema = dict(schema)
    if "anyOf" in schema:  # Optional[X] -> X (nullable)
        branches = [b for b in schema["anyOf"] if b.get("type") != "null"]
        merged = {**(branches[0] if branches else {}), **{k: v for k, v in schema.items() if k != "anyOf"}}
        merged["nullable"] = len(branches) != len(schema["anyOf"])
        schema = merged
    out = {k: v for k, v in schema.items() if k in _ALLOWED_SCHEMA_KEYS}
    if "properties" in out:
        out["properties"] = {k: to_gemini_schema(v) for k, v in out["properties"].items()}
    if "items" in out:
        out["items"] = to_gemini_schema(out["items"])
    return out


def _declaration(spec: ToolSpec, behavior: str) -> types.FunctionDeclaration:
    kwargs: dict = {"name": spec.name, "description": spec.description}
    params = to_gemini_schema(spec.input_schema)
    if params.get("properties"):
        kwargs["parameters"] = params
    if behavior:
        kwargs["behavior"] = types.Behavior[behavior]
    return types.FunctionDeclaration(**kwargs)


class GeminiLiveModel(VoiceModel):
    """Speech-to-speech via the Gemini Live API (free tier works with an AI Studio key)."""

    def __init__(self, settings: Settings):
        if not settings.gemini_api_key:
            raise RuntimeError(
                "GEMINI_API_KEY is required when VOICE_MODEL=gemini_live"
            )

        self.s = settings

        self.client = genai.Client(
            api_key=settings.gemini_api_key,
            http_options=types.HttpOptions(
                api_version="v1beta"
            ),
        )

    def _config(self, specs: list[ToolSpec]) -> types.LiveConnectConfig:
        s = self.s
        manual = s.gemini_turn_mode == "manual"                            # We explicitly indicates when a user's speech starts and ends.
        return types.LiveConnectConfig(
            response_modalities=["AUDIO"],
            system_instruction=s.system_prompt,
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=s.gemini_voice)
                )
            ),
            input_audio_transcription=types.AudioTranscriptionConfig(),
            output_audio_transcription=types.AudioTranscriptionConfig(),
            realtime_input_config=types.RealtimeInputConfig(
                automatic_activity_detection=types.AutomaticActivityDetection(disabled=manual)
            ),
            tools=[types.Tool(function_declarations=[_declaration(t, s.gemini_tool_behavior) for t in specs])]
            if specs
            else None,
        )

    async def _send_clip(self, session, pcm: bytes) -> None:
        """Send one recorded clip as a single user turn."""
        manual = self.s.gemini_turn_mode == "manual"
        if manual:
            await session.send_realtime_input(activity_start=types.ActivityStart())
        mime = f"audio/pcm;rate={LIVE_INPUT_RATE}"
        for i in range(0, len(pcm), _CHUNK_BYTES):
            await session.send_realtime_input(audio=types.Blob(data=pcm[i : i + _CHUNK_BYTES], mime_type=mime))
        if manual:
            await session.send_realtime_input(activity_end=types.ActivityEnd())
        else:  # let Gemini's own VAD see the end of speech, then flush
            silence = b"\x00" * (LIVE_INPUT_RATE * 2)  # 1 s
            await session.send_realtime_input(audio=types.Blob(data=silence, mime_type=mime))
            await session.send_realtime_input(audio_stream_end=True)

    async def _run_tool(self, fc, tools: MCPConnection, records: list[ToolCallRecord]) -> types.FunctionResponse:
        args = dict(fc.args or {})
        try:
            result = await tools.call_tool(fc.name, args)
            records.append(ToolCallRecord(fc.name, args, result))
            payload = {"result": result}
        except Exception:
            log.exception("MCP tool '%s' failed", fc.name)
            records.append(ToolCallRecord(fc.name, args, "error", is_error=True))
            payload = {"error": "The tool failed to run."}  # no internals spoken back to the caller
        return types.FunctionResponse(id=fc.id, name=fc.name, response=payload)


    async def stream_turn(self, audio_chunks, tools: MCPConnection, emit) -> None:
        """Stream microphone PCM into Gemini and stream generated audio back.

        Incoming chunks must be raw mono PCM16 at 16 kHz. Outgoing audio events
        are raw mono PCM16 at 24 kHz, sent as binary WebSocket frames.
        """
        records: list[ToolCallRecord] = []
        mime = f"audio/pcm;rate={LIVE_INPUT_RATE}"

        async with self.client.aio.live.connect(
            model=self.s.gemini_live_model, config=self._config(tools.tools)
        ) as session:
            async def send_microphone():
                manual = self.s.gemini_turn_mode == "manual"
                if manual:
                    await session.send_realtime_input(activity_start=types.ActivityStart())
                async for chunk in audio_chunks:
                    if chunk:
                        await session.send_realtime_input(
                            audio=types.Blob(data=chunk, mime_type=mime)
                        )
                if manual:
                    await session.send_realtime_input(activity_end=types.ActivityEnd())
                else:
                    await session.send_realtime_input(audio_stream_end=True)

            sender = asyncio.create_task(send_microphone())
            await emit({"type": "status", "status": "processing", "message": "Understanding your request"})
            try:
                async for msg in session.receive():
                    if msg.data:
                        await emit({"type": "audio_chunk", "data": msg.data})
                    sc = msg.server_content
                    if sc:
                        if sc.input_transcription and sc.input_transcription.text:
                            await emit({"type": "transcript", "role": "user", "text": sc.input_transcription.text})
                        if sc.output_transcription and sc.output_transcription.text:
                            await emit({"type": "transcript", "role": "assistant", "text": sc.output_transcription.text})
                        if sc.turn_complete:
                            break
                    if msg.tool_call:
                        responses = []
                        for fc in msg.tool_call.function_calls:
                            await emit({"type": "tool_start", "name": fc.name})
                            response = await self._run_tool(fc, tools, records)
                            record = records[-1]
                            await emit({"type": "tool_complete", "name": fc.name, "is_error": record.is_error})
                            responses.append(response)
                        if responses:
                            await session.send_tool_response(function_responses=responses)
                await sender
            finally:
                if not sender.done():
                    sender.cancel()
                    try:
                        await sender
                    except asyncio.CancelledError:
                        pass
            await emit({"type": "tools", "items": [
                {"name": r.name, "args": r.args, "result": r.result, "is_error": r.is_error}
                for r in records
            ]})

    async def converse(self, pcm16k: bytes, tools: MCPConnection) -> VoiceTurn:
        out_pcm = bytearray()
        heard: list[str] = []
        said: list[str] = []
        records: list[ToolCallRecord] = []

        async with self.client.aio.live.connect(model=self.s.gemini_live_model, config=self._config(tools.tools)) as session:
            await self._send_clip(session, pcm16k)
            async for msg in session.receive():
                if msg.data:
                    out_pcm.extend(msg.data)
                sc = msg.server_content
                if sc:
                    if sc.input_transcription and sc.input_transcription.text:
                        heard.append(sc.input_transcription.text)
                    if sc.output_transcription and sc.output_transcription.text:
                        said.append(sc.output_transcription.text)
                    if sc.turn_complete:
                        break
                if msg.tool_call:
                    responses = [await self._run_tool(fc, tools, records) for fc in msg.tool_call.function_calls]
                    await session.send_tool_response(function_responses=responses)

        if not out_pcm:
            raise RuntimeError("Gemini Live returned no audio")
        return VoiceTurn(
            audio=AudioResult(pcm_to_wav(bytes(out_pcm), LIVE_OUTPUT_RATE), "audio/wav"),
            user_transcript="".join(heard).strip(),
            reply_text="".join(said).strip(),
            tool_calls=records,
        )
