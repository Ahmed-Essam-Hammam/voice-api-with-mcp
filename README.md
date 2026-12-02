# Voice ↔ MCP API

A speech-in / speech-out API. A browser streams microphone audio over a WebSocket to a FastAPI backend, which relays it to **Gemini Live**. The model can call tools on any **MCP server** while it answers, and the spoken reply is streamed back to the browser in real time.

A small React frontend is included as a reference client.

```
┌────────────┐  PCM16 16 kHz   ┌───────────────┐   Gemini Live    ┌──────────────┐
│  Browser   │ ──────────────▶ │   FastAPI     │ ──────────────▶ │  Gemini API  │
│  (React)   │ ◀────────────── │  /v1/voice/   │ ◀────────────── │              │
└────────────┘  PCM16 24 kHz   │    stream     │   tool calls     └──────────────┘
                + JSON events  └───────┬───────┘
                                       │ MCP (stdio or streamable HTTP)
                                       ▼
                               ┌───────────────┐
                               │  MCP server   │
                               └───────────────┘
```

## Features

- Bidirectional audio streaming over WebSocket (one conversational turn per connection)
- Native tool calling through Gemini Live, backed by any MCP server (stdio or streamable HTTP)
- Token-based authentication (multiple tokens, constant-time comparison)
- Live transcripts of both the user and the assistant, plus tool-call status events
- Pluggable **voice model** and **MCP block**: swap in your own class with an environment variable
- Bundled demo MCP server (`get_current_time`, `calculate`) for trying things out

## Project structure

```
.
├── app/
│   ├── main.py              # FastAPI app: /health, /v1/auth/verify, WS /v1/voice/stream
│   ├── config.py            # Settings (environment variables / .env)
│   ├── auth.py              # Bearer token validation
│   ├── audio.py             # PCM helpers and sample-rate constants
│   ├── loader.py            # Loads "package.module:ClassName" plug-ins
│   ├── voice_model/         # Voice model block (speech in → speech out)
│   │   ├── gemini_live.py   #   Gemini Live adapter (streaming)
│   │   ├── mock.py          #   No-API-key stub
│   │   └── selfhosted.py    #   Placeholder for your own model
│   └── mcp_block/           # MCP block (lists and executes tools)
│       ├── base.py          #   Abstract interfaces
│       └── client.py        #   Generic MCP client (stdio / HTTP)
├── mcp_servers/
│   └── demo_server.py       # Demo MCP server
├── frontend/                # Vite + React + TypeScript reference client
├── pyproject.toml
├── uv.lock
├── makefile
├── Dockerfile
└── .env.example
```

## Requirements

- Python 3.11+ and [uv](https://docs.astral.sh/uv/)
- A Gemini API key (a free key from [Google AI Studio](https://aistudio.google.com/apikey) works)
- Node.js (current LTS) for the frontend
- Docker, optionally

## Quick start

### 1. Backend

```bash
uv sync
cp .env.example .env
```

Edit `.env` and set at least:

```ini
API_TOKENS=<your-token>
GEMINI_API_KEY=<your-gemini-key>
```

Generate a strong token with:

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Start the API:

```bash
make run-back          # same as: uvicorn app.main:app
```

Check it is up:

```bash
curl http://localhost:8000/health
# {"status":"ok"}
```

### 2. Frontend

```bash
cd frontend
cp .env.example .env   # set VITE_API_BASE_URL if the API is not on http://localhost:8000
npm install
npm run dev            # or, from the repo root: make run-front
```

Open <http://localhost:5173>, paste one of your `API_TOKENS`, click **Confirm**, then tap the microphone, speak, and tap again to finish your message.

> Browsers only allow microphone access on `localhost` or over HTTPS.

## Configuration

All settings are read from environment variables or a `.env` file in the working directory.

| Variable | Default | Description |
| --- | --- | --- |
| `API_TOKENS` | *(required)* | Comma-separated list of accepted tokens. The app refuses to start if empty. |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Comma-separated origins allowed to call the HTTP endpoints from a browser. |
| `VOICE_MODEL` | `gemini_live` | `gemini_live`, `mock`, `selfhosted`, or `package.module:ClassName`. |
| `GEMINI_API_KEY` | *(required for `gemini_live`)* | Gemini API key. |
| `GEMINI_LIVE_MODEL` | `gemini-3.8-live` | Live model name. |
| `GEMINI_VOICE` | `Puck` | Prebuilt voice name. |
| `GEMINI_TOOL_BEHAVIOR` | `BLOCKING` | `BLOCKING` waits for the tool result before speaking. `NON_BLOCKING` keeps talking while the tool runs. Leave empty to omit (needed by some preview models). |
| `GEMINI_TURN_MODE` | `manual` | `manual`: the client marks the end of the clip. `auto`: rely on Gemini's own voice activity detection. |
| `SYSTEM_PROMPT` | helpful voice assistant, short answers | System instruction sent to the model. |
| `MCP_BLOCK` | `default` | `default` or `package.module:ClassName`. |
| `MCP_TRANSPORT` | `stdio` | `stdio` or `http`. |
| `MCP_COMMAND` | *(current Python)* | stdio: executable to launch. |
| `MCP_ARGS` | *(bundled demo server)* | stdio: arguments for the command. |
| `MCP_URL` | `http://localhost:8001/mcp` | http: streamable-HTTP endpoint of the MCP server. |
| `MCP_AUTH_TOKEN` | *(empty)* | http: bearer token sent to the MCP server. |
| `MCP_TOOL_ALLOWLIST` | *(empty = all)* | Comma-separated tool names the model may use. |
| `MCP_TOOL_TIMEOUT_S` | `20` | Per-tool-call timeout in seconds. |
| `MAX_AUDIO_SECONDS`, `REQUEST_TIMEOUT_S` | `60`, `90` | Defined in settings but not used by the streaming endpoint. The stream is capped at 16 MiB. |

## Docker

The image runs the API only. Build and run it like this:

```bash
docker build -t voice-api .

docker run --rm -p 8000:8000 \
  -v "$(pwd)/.env:/app/.env:ro" \
  voice-api
```

Mounting `.env` keeps secrets out of the image. It is also the safest way to pass the file, because `docker run --env-file` does not strip the inline `# comments` used in `.env.example`.

You can also pass variables directly:

```bash
docker run --rm -p 8000:8000 \
  -e API_TOKENS=your-token \
  -e GEMINI_API_KEY=your-gemini-key \
  -e CORS_ORIGINS=https://app.example.com \
  voice-api
```

Notes:

- The container listens on `0.0.0.0:8000` and has a health check against `/health`.
- To reach an MCP server running on your host, use `MCP_URL=http://host.docker.internal:8001/mcp` (on Linux add `--add-host=host.docker.internal:host-gateway`).
- With `MCP_TRANSPORT=stdio` and a custom `MCP_COMMAND` (for example `npx`), that command must exist inside the image. Extend the Dockerfile or use the `http` transport instead.
- Behind a reverse proxy, forward WebSocket upgrades and serve over HTTPS so the browser can use `wss://` and the microphone.

## API reference

### `GET /health`

Returns `{"status": "ok"}`.

### `POST /v1/auth/verify`

Checks a token without opening a voice session.

```bash
curl -X POST http://localhost:8000/v1/auth/verify \
  -H "Authorization: Bearer <token>"
# {"authenticated": true, "message": "Authentication successful"}
```

Responds with `401` and `WWW-Authenticate: Bearer` if the token is invalid.

### `WS /v1/voice/stream`

One conversational turn per connection.

| Step | Direction | Message |
| --- | --- | --- |
| 1 | client → server | `{"type": "auth", "token": "<token>"}` |
| 2 | server → client | `{"type": "authenticated"}`, or `{"type": "error", ...}` and close code `4401` |
| 3 | client → server | `{"type": "start"}` |
| 4 | server → client | `{"type": "status", "status": "listening", ...}` |
| 5 | client → server | Binary frames: raw mono PCM, 16-bit little-endian, **16 kHz** |
| 6 | client → server | `{"type": "end"}` when the user finishes speaking |
| 7 | server → client | Events (below), with binary frames of reply audio: raw mono PCM16 at **24 kHz** |
| 8 | server → client | `{"type": "done"}` |

Server events (JSON):

| `type` | Fields | Meaning |
| --- | --- | --- |
| `status` | `status`, `message` | Progress (`listening`, `processing`). |
| `transcript` | `role` (`user` or `assistant`), `text` | Incremental transcription. |
| `tool_start` | `name` | The model started a tool call. |
| `tool_complete` | `name`, `is_error` | The tool call finished. |
| `tools` | `items[]` (`name`, `args`, `result`, `is_error`) | Summary of all tool calls in the turn. |
| `error` | `message` | The turn failed. |
| `done` | | The turn is complete. |

## Using your own MCP server

The default client works with any MCP server. The model discovers the tools automatically.

**Streamable HTTP**

```ini
MCP_TRANSPORT=http
MCP_URL=https://mcp.example.com/mcp
MCP_AUTH_TOKEN=<optional bearer token>
```

**stdio**

```ini
MCP_TRANSPORT=stdio
MCP_COMMAND=python
MCP_ARGS=path/to/server.py --some-flag
```

Restrict what the model can call with `MCP_TOOL_ALLOWLIST=tool_a,tool_b`.

To try the bundled demo server over HTTP on its own:

```bash
python mcp_servers/demo_server.py --transport http   # serves http://127.0.0.1:8001/mcp
```

## Extending

Both blocks can be replaced with your own class, referenced as `package.module:ClassName`. The class receives the `Settings` object in its constructor.

- **Voice model:** set `VOICE_MODEL=my_pkg.module:MyModel`. Subclass `VoiceModel` (`app/voice_model/base.py`) and implement `converse(pcm16k, tools)`. The WebSocket endpoint additionally requires a `stream_turn(audio_chunks, tools, emit)` method, as implemented in `gemini_live.py`.
- **MCP block:** set `MCP_BLOCK=my_pkg.module:MyBlock`. Subclass `MCPBlock` (`app/mcp_block/base.py`) so that `connect()` yields an `MCPConnection` exposing `tools` and `call_tool(name, arguments)`.

The module must be importable from the app's working directory (or installed in the environment).
