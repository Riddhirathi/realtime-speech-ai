# Orchestrator Service

Node.js + TypeScript WebSocket server that sits at the center of the voice pipeline. It receives raw PCM16 audio from the browser, applies an RMS energy gate to identify voiced frames, streams those frames to the STT service, drives the LLM and TTS stages, and returns synthesized audio back to the browser — all over a single persistent WebSocket connection.

---

## Starting the Service

```bash
cd orchestrator-service
npm install
npm run dev        # tsx watch — restarts on file changes
```

For a compiled build:

```bash
npm run build      # compiles TypeScript → dist/
npm start          # runs node dist/index.js
```

WebSocket endpoint once running:

```
ws://localhost:3000/ws/audio
```

The HTTP server at `http://localhost:3000` also serves the browser client and exposes `/health`.

---

## Environment Variables

Copy `.env.example` to `.env` and adjust as needed.

| Variable | Default | Description |
|----------|---------|-------------|
| `PORT` | `3000` | HTTP and WebSocket server port |
| `RMS_SPEECH_THRESHOLD` | `600` | Minimum RMS energy (PCM16 0–32767 scale) for a frame to be forwarded to STT |
| `STT_WS_URL` | `ws://${REMOTE_IP}:7003` | WebSocket URL of the STT service |
| `TTS_STREAM_URL` | `http://${REMOTE_IP}:7002` | HTTP base URL of the TTS service |
| `VLLM_BASE_URL` | `http://${REMOTE_IP}:8000` | Base URL of the vLLM inference server |
| `VLLM_MODEL_ID` | `Qwen/Qwen2.5-3B-Instruct` | Model ID passed in LLM requests (must match what vLLM serves) |
| `LLM_MAX_NEW_TOKENS` | `256` | Maximum tokens in the LLM reply |
| `LLM_TEMPERATURE` | `0.6` | Sampling temperature |
| `LLM_SYSTEM_PROMPT` | _(built-in default)_ | System prompt for the conversational assistant persona |
| `REMOTE_IP` | — | Fallback IP for all service URLs when individual overrides are not set |

---

## Source Layout

```
src/
  index.ts                       — HTTP server, static file serving, WebSocket upgrade handler
  config.ts                      — Environment variables and pipeline constants
  types/
    session.ts                   — ClientSession type definition
  audio/
    ringBuffer.ts                — Re-chunks incoming audio into fixed-size frames
    energy.ts                    — RMS energy calculation for the speech gate
  vad/
    speechDetector.ts            — Energy-gate state machine: voiced / silence detection
  pipeline/
    voicePipeline.ts             — Full turn: STT → LLM → TTS → audio reply
    sentenceBuffer.ts            — Accumulates LLM tokens into complete sentences for TTS
    vllmClient.ts                — Streams tokens from the vLLM SSE endpoint
  session/
    sessionManager.ts            — Per-connection lifecycle, barge-in, conversation history
```

---

## Data Flow

```mermaid
flowchart TD
    A["Browser mic (PCM16, 16 kHz)"] --> B["WebSocket /ws/audio"]
    B --> C["sessionManager: buffer audio frames"]
    C --> D["speechDetector: energy gate — voiced vs. silence"]
    D --> E["voicePipeline: open per-session STT WebSocket"]
    E --> F["STT service :7003 — streaming faster-whisper"]
    F --> G["vllmClient: stream tokens from vLLM :8000"]
    G --> H["sentenceBuffer: collect tokens into sentences"]
    H --> I["TTS service :7002 — Kokoro streaming PCM16"]
    I --> J["PCM16 audio chunks streamed back over WebSocket"]
    J --> A
```
