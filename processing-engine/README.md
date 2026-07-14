# Processing Engine

Two standalone GPU inference services that handle the heavy lifting of the voice pipeline. Both run on the same NVIDIA GPU and share a model cache volume.

```
PCM16 frames  →  STT service (faster-whisper)  →  transcripts
sentence text  →  TTS service (Kokoro)          →  PCM16 audio chunks
```

The LLM is served separately by vLLM — see `docker-compose.yml`.

---

## Services

**STT service** (`stt_service.py`, port 7003) — FastAPI + WebSocket. The orchestrator opens a dedicated `ws://<host>:7003/ws/stt` connection per session, streams PCM16 frames, and receives partial and final transcript JSON in return. Uses `faster-whisper medium` in int8 mode on CUDA.

**TTS service** (`tts-service.py`, port 7002) — FastAPI HTTP. Accepts `POST /tts/stream` with `{ "text": "..." }` and returns a stream of length-prefixed PCM16 chunks (`4-byte LE length` + raw PCM bytes). Uses Kokoro-82M at 24 kHz. Pluggable: set `TTS_PROVIDER` to switch to ElevenLabs or Rumik without changing any code.

---

## Source Layout

```
stt_service.py          — FastAPI + WebSocket STT entry point (port 7003)
tts-service.py          — FastAPI streaming TTS entry point (port 7002)
app/
  config.py             — All tunables, read from environment variables
  tts_providers.py      — Kokoro / ElevenLabs / Rumik provider implementations
  models/
    __init__.py         — Shared model singletons
    stt.py              — faster-whisper runtime (streaming transcription)
    tts.py              — Kokoro runtime (streaming PCM16 output)
    emotion_detector.py — Speech emotion classifier (wav2vec2, runs on CPU)
    turn_detector.py    — Smart Turn v3 ONNX model (end-of-utterance detection)
```

---

## Running with Docker Compose (recommended)

Requires the **NVIDIA Container Toolkit** on the host.

```bash
cd processing-engine
docker compose up --build -d      # build image and start STT + TTS + vLLM
docker compose ps                 # check health status
docker compose logs -f stt        # tail a specific service
docker compose down               # stop everything
```

The first start downloads all models (Whisper, Kokoro, Smart Turn, Qwen) into a persistent `hf-cache` Docker volume. Subsequent starts skip the download.

Health checks:

```bash
curl http://localhost:7003/health    # STT
curl http://localhost:7002/health    # TTS
curl http://localhost:8000/v1/models # vLLM
```

---

## Running Manually (without Docker)

```bash
# Install dependencies (torch already required on the host with CUDA)
pip install -r requirements.txt

# STT service (port 7003)
PYTHONPATH=. python stt_service.py

# TTS service (port 7002) — separate terminal
PYTHONPATH=. python tts-service.py
```

---

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `HF_HOME` | _(unset)_ | Local directory for caching downloaded model weights |
| `STT_NUM_WORKERS` | `4` | Concurrent transcription workers (separate CUDA streams) |
| `STT_DEVICE` | `cuda` | Set to `cpu` if GPU ctranslate2/cuDNN mismatches occur |
| `TURN_DETECTION` | `on` | Enable Smart Turn v3 end-of-utterance detection |
| `EMOTION_DETECTION` | `on` | Enable speech emotion tagging per utterance |
| `EMOTION_MODEL` | `superb/wav2vec2-base-superb-er` | HuggingFace model ID for the emotion classifier |
| `EMOTION_NEUTRAL_OVERRIDE` | `0.3` | Threshold below which a neutral prediction is suppressed |
| `TTS_PROVIDER` | `kokoro` | TTS backend: `kokoro`, `elevenlabs`, or `rumik` |
| `ELEVENLABS_API_KEY` | _(unset)_ | ElevenLabs API key (activates ElevenLabs when set) |
| `ELEVENLABS_VOICE_ID` | `21m00Tcm4TlvDq8ikWAM` | ElevenLabs voice ID |
| `ELEVENLABS_MODEL` | `eleven_flash_v2_5` | ElevenLabs model |
| `RUMIK_API_KEY` | _(unset)_ | Rumik API key (activates Rumik when set) |
| `RUMIK_MODEL` | `mulberry` | Rumik model name |
| `RUMIK_SPEAKER` | `speaker_1` | Rumik speaker ID |
