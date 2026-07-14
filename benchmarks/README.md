# Benchmarks

Simulates real browser clients against the voice pipeline orchestrator over WebSocket — streaming PCM audio in, collecting synthesized audio out — across several concurrency levels. Produces reproducible baselines you can diff against after any infrastructure change.

---

## What Gets Measured

**`bench.py`** measures **client-perceived end-to-end latency**: the time from completing the audio upload to receiving the spoken reply. It runs at 1, 5, and 10 concurrent users by default and reports min, median, mean, p95, max, and throughput.

Per-stage timings (STT / LLM / TTS) are invisible to the WebSocket client — read them from the **orchestrator and processing-engine logs** instead. Every request logs a line like:

```
⏱️  [id] compute STT=280 LLM=1200 TTS=150ms | wait STT=0 LLM=50 TTS=0ms | total=1680ms roundTrip=...
```

Each stage is split into `compute` (active GPU time) and `wait` (time queued behind other requests on the per-model lock). Under concurrent load the `wait` column shows exactly how much time serialization is costing — that's the number batching or multi-worker changes are intended to reduce.

---

## Setup

```bash
cd benchmarks
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt

# Generate the fixed test clip (16 kHz mono WAV)
python generate_sample.py
```

Make sure the processing engine and orchestrator are both running before you start the harness.

---

## Running the Harness

```bash
# Defaults: ws://localhost:3000/ws/audio, sample.wav, concurrency levels 1/5/10
python bench.py

# Target a remote orchestrator or add more concurrency levels
python bench.py --url ws://192.168.1.5:3000/ws/audio --levels 1,5,10,20

# Pace frames at 100 ms each — realistic mic upload profile
python bench.py --realtime

# Save results to CSV for tracking changes across runs (appends one row per request)
python bench.py --csv runs.csv --label baseline
python bench.py --csv runs.csv --label after-batching
```

> **For stable, comparable numbers**: run the processing engine with `LLM_DETERMINISTIC=true`. Greedy decoding produces the same reply (and therefore the same reply length) every time for a fixed input, so latency isn't skewed by variable output length between runs.

---

## Reading the Output

```
=== 5 concurrent user(s) ===
  success: 5/5   wall: 18.40s
  latency (end-of-upload -> reply): min=3600 median=7200 mean=7100 p95=11000 max=11200 (ms)
  throughput: 0.27 replies/sec
```

Expect latency to grow roughly linearly with concurrency and throughput to stay essentially flat. The engine serializes each model behind an `asyncio.Lock`, so concurrent requests queue on a single GPU rather than run in parallel. This serial behavior is the intended baseline — the thing to beat once batching or multi-worker support is introduced.

---

## Flags

| Flag | Effect |
|------|--------|
| `--no-warmup` | Skip the first (typically slower) inference; useful for isolating steady-state latency |
| `--realtime` | Stream frames at real-time pace; omit to blast frames and isolate server-side compute only |
| `--timeout N` | Per-request timeout in seconds (default 180; high concurrency can queue long on one GPU) |
| `--csv FILE` | Append one row per request to FILE for cross-run comparison |
| `--label NAME` | Tag attached to all CSV rows in this run |

`latency_ms` excludes the client's own upload time. A real user additionally waits out the ~800 ms VAD end-of-speech hangover after they stop talking.
