# Realtime Speech AI

A real-time speech-to-speech conversational AI backend designed to deliver low-latency interactions on a single consumer GPU. Instead of waiting for each stage of the pipeline to finish, speech recognition, language generation, and speech synthesis operate simultaneously, allowing users to hear the assistant begin responding while the remainder of the response is still being generated.

Audio captured in the browser is streamed to the backend over a WebSocket connection, where it passes through a fully streaming processing pipeline before being returned to the client as continuous audio.

![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?style=for-the-badge&logo=typescript&logoColor=white)
![Node.js](https://img.shields.io/badge/Node.js-339933?style=for-the-badge&logo=nodedotjs&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-2496ED?style=for-the-badge&logo=docker&logoColor=white)
![CUDA](https://img.shields.io/badge/CUDA-76B900?style=for-the-badge&logo=nvidia&logoColor=white)
![WebSocket](https://img.shields.io/badge/WebSockets-010101?style=for-the-badge)
![vLLM](https://img.shields.io/badge/vLLM-Inference-orange?style=for-the-badge)
![Whisper](https://img.shields.io/badge/Faster--Whisper-STT-blue?style=for-the-badge)
![Kokoro](https://img.shields.io/badge/Kokoro-TTS-purple?style=for-the-badge)
![ONNX](https://img.shields.io/badge/ONNX-005CED?style=for-the-badge&logo=onnx&logoColor=white)

---

## Demo

A 43-second walkthrough of a live conversation — turn-taking, barge-in, and streaming TTS in action.

▶️ [Watch the demo](docs/demo.mp4)

---

## Architecture

### Pipeline Architecture

```text
Browser 
  |
  |  WebSocket  
  v
Node Orchestrator
  |  - Sentence Buffer
  |  - Session Management
  |  - energy gate (RMS)
  |  - Barge-in Controller, 10-turn history
  |
  +--WS--> STT Service    faster-whisper 
  |  <--   partial + final transcripts
  |
  |  on final transcript:
  +--SSE-> vLLM           Qwen2.5-0.5B-Instruct (token stream)
  |  <--   tokens -> sentence buffer
  |
  |  per complete sentence:
  +--HTTP-> TTS Service   Kokoro-82M (length-prefixed PCM16 chunks)
  |  <--   PCM16 audio chunks
  |
  v
Browser (AudioWorklet ring buffer, gapless streaming playback)
```

The stages overlap: STT runs continuously while the user speaks; the LLM starts on the first final transcript; TTS starts on the first complete sentence; the browser plays chunk one while later sentences are still being synthesized. That overlap is what produces the low TTFA.

---

## Performance

For conversational voice systems, overall response time is less important than Time To First Audio (TTFA) - the delay between the user finishing a thought and hearing the assistant begin speaking.

| Metric             | Result                     |
| ------------------ | -------------------------- |
| Endpoint Detection | Energy gate (no VAD model) |
| STT                | faster-whisper (streaming) |
| Single User TTFA   | **~1.7 s**           |
| 10-user throughput | **1.53 rps**         |

Two architectural decisions are primarily responsible for the low latency:

- All pipeline components operate concurrently rather than sequentially, allowing STT, LLM inference, and TTS synthesis to overlap.
- A lightweight RMS-based energy detector replaces traditional VAD endpointing, eliminating the typical ~800 ms delay introduced by VAD hangover windows.

---

## Capabilities

- **Semantic turn-taking** — Instead of relying solely on pauses in speech, the backend uses Smart Turn v3 (ONNX running on CPU) to determine whether the speaker has genuinely completed a conversational turn. This greatly reduces interruptions caused by brief hesitations or natural pauses.
- **Barge-in** — speaking while the assistant is talking cancels the in-flight LLM generation and TTS stream mid-flight; the browser stops playback immediately via `audio_cancel`
- **Conversation memory** — The last 10 turns are included in every LLM prompt
- **End-to-End Streaming Pipeline** — Microphone → Energy Gate → Streaming STT → Streaming LLM (SSE) → Sentence Buffer → Streaming TTS → Gapless Browser Playback
- **Tone awareness** — A speech emotion classifier tags each utterance (happy / angry / sad / …) and passes the tag to the LLM as a soft nudge toward empathetic replies
- **Designed for one GPU** — Qwen2.5-0.5B-Instruct, STT, and TTS coexist on a 12 GB card with VRAM headroom left over

---

## Service Reference

### Orchestrator Service

Central coordinator. Accepts WebSocket audio from the browser, re-frames it into 100 ms chunks, and drives the full streaming pipeline.

- **Energy gate** — forwards frames whose RMS exceeds the configured threshold to the session's STT WebSocket; after a short quiet window, sends `{ "silence": true }` to trigger finalization
- **Per-session STT WebSocket** — each browser session gets its own dedicated connection to the STT service; no cross-session sharing
- **Sentence buffer** — collects LLM tokens until a sentence boundary, then fires the complete sentence to TTS
- **Barge-in** — a new final transcript from STT aborts any in-flight `AbortController`-tracked turn and sends `audio_cancel` to the browser to halt playback immediately

### STT Service

FastAPI + WebSocket server. The orchestrator opens `ws://<gpu>:7003/ws/stt` per session, streams raw PCM16 frames, and receives partial and final transcript JSON messages.

- Model: `faster-whisper medium`, int8 quantized, CUDA
- `STT_NUM_WORKERS` (default 4) allows multiple concurrent transcriptions on separate CUDA streams
- Partials only re-decode a trailing window — avoids the O(n²) cost of re-processing an ever-growing audio buffer
- Final detection: transcript stable for ~300 ms **and** silence signal received from the orchestrator

### vLLM

OpenAI-compatible HTTP inference server with continuous batching. The orchestrator calls `/v1/chat/completions` with `stream: true` and feeds the resulting token stream through the sentence buffer.

Default model: `Qwen/Qwen2.5-0.5B-Instruct` (~6 GB bf16; fits alongside STT and TTS on a 12 GB card at `--gpu-memory-utilization=0.65`). Use `Qwen/Qwen2.5-0.5B-Instruct` (int4) if it runs out of memory.

### TTS Service

FastAPI server. `POST /tts/stream` takes `{ "text": "..." }` and streams back length-prefixed PCM16 chunks (`4-byte little-endian length` followed by raw PCM bytes).

Default: Kokoro-82M at 24 kHz output.

---

## Scope & Production Gap

This is a portfolio project, not a product, and the line was drawn deliberately.
The target was a specific, falsifiable one: *a real-time voice agent that feels
natural to talk to, running entirely on a single 12 GB consumer GPU.* Everything
required to hit that bar is built — fully streaming STT → LLM → TTS with
sub-second perceived latency, semantic turn-taking, barge-in, and conversation
memory.

What was **intentionally not built**, because each is a project in itself:

- **Horizontal scale-out** — queue-backed, load-balanced GPU worker pools with
  autoscaling. The services are stateless per request, so the design admits this,
  but the infrastructure isn't here.
- **Persistence & multi-tenancy** — Postgres/Redis, auth, per-user history.
- **Telephony** — SIP/PSTN, so the agent could answer an actual phone call.
- **Production hardening** — observability, tracing, rate limiting, graceful
  degradation, load testing beyond the included harness.
- **Robust affect detection** — the current SER is trained on acted emotion, so
  tone is a noisy signal useful as an LLM nudge, not a production-grade classifier.

---

## Future Ideas

Directions worth exploring if this moved past portfolio scope — deliberately not
built here, but scoped enough to be picked up:

- **Production-grade affect detection** — replace the acted-emotion SER model with
  one trained on natural conversational speech, or fuse audio tone with text
  sentiment for a steadier signal.
- **Emotion-aware streaming TTS** — carry the detected tone into the TTS request
  itself (voice style/stability, not just the LLM prompt) so the assistant's
  *voice*, not just its words, reflects the user's mood.
- **Horizontal scale-out** — put STT/LLM/TTS behind a queue-backed worker pool
  with autoscaling, so the system isn't bound to a single GPU box.
- **Durable session state** — Postgres for per-user conversation history, Redis
  for hot session state, so a session survives an orchestrator restart.
- **Telephony bridge** — SIP/PSTN ingress so the agent can answer a real phone
  call instead of a browser tab.
