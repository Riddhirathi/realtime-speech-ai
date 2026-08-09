"""Speech emotion recognition (SER) — a soft signal for HOW the user spoke.

Runs a wav2vec2 audio-classification model on CPU alongside the STT and returns
the top emotion for an utterance. Fed to the LLM so replies can be empathetic.

NOTE: SER models are trained mostly on *acted* emotion, so on real conversational
speech this is a noisy hint, not ground truth — treat it as a nudge, not fact.

Safe by design: if the model can't load or inference errors, detect() returns
None and the pipeline behaves exactly as before.

Env:
  EMOTION_DETECTION=off    disable entirely
  EMOTION_MODEL=...        HF model id (default superb/wav2vec2-base-superb-er;
                           for 8 emotions try
                           ehcalabres/wav2vec2-lg-xlsr-en-speech-emotion-recognition)
"""

import os

import numpy as np

SAMPLE_RATE = 16000
MAX_SECONDS = 10
MAX_SAMPLES = SAMPLE_RATE * MAX_SECONDS
MIN_SAMPLES = SAMPLE_RATE // 2  # <0.5s is too short to judge tone

EMOTION_MODEL = os.getenv("EMOTION_MODEL", "superb/wav2vec2-base-superb-er")
# SER models skew heavily to "neutral". If the top non-neutral emotion clears
# this confidence, surface it instead of a bland neutral. Tune per model/mic.
NEUTRAL_OVERRIDE_CONF = float(os.getenv("EMOTION_NEUTRAL_OVERRIDE", "0.3"))

# Normalize common SER label abbreviations to plain words the LLM understands.
LABEL_MAP = {
    "neu": "neutral", "hap": "happy", "ang": "angry", "sad": "sad",
    "exc": "excited", "fru": "frustrated", "fea": "fearful", "fear": "fearful",
    "dis": "disgust", "sur": "surprised", "cal": "calm",
}


def _trim_trailing_silence(audio: np.ndarray) -> np.ndarray:
    """Cut trailing near-silence (the endpointing tail) so it doesn't dilute
    the emotion toward "neutral"."""
    absa = np.abs(audio)
    if not absa.size:
        return audio
    thresh = max(0.01, float(absa.max()) * 0.1)
    voiced = np.where(absa > thresh)[0]
    if not voiced.size:
        return audio
    end = min(len(audio), int(voiced[-1]) + SAMPLE_RATE // 10)
    return audio[:end]


def _normalize_label(raw_label: str) -> str:
    return LABEL_MAP.get(raw_label.lower(), raw_label.lower())


def _select_label(
    probs: np.ndarray, id2label: dict, neutral_override_conf: float
) -> tuple[str, float]:
    """Pick the top emotion, preferring a confident non-neutral runner-up over
    a neutral-heavy default (SER models skew heavily toward "neutral")."""
    order = np.argsort(probs)[::-1]
    labels = [_normalize_label(str(id2label[int(i)])) for i in order]

    best_rank = 0
    if labels[0] == "neutral" and len(order) > 1:
        if float(probs[order[1]]) >= neutral_override_conf:
            best_rank = 1

    best = int(order[best_rank])
    return labels[best_rank], float(probs[best])


class EmotionDetector:
    def __init__(self) -> None:
        self.model = None
        self.feature_extractor = None
        self.available = False
        self._torch = None

    def load(self) -> None:
        if os.getenv("EMOTION_DETECTION", "on").lower() in ("0", "off", "false", "no"):
            print("Emotion detection disabled (EMOTION_DETECTION=off).", flush=True)
            return
        try:
            import torch
            from transformers import AutoFeatureExtractor, AutoModelForAudioClassification

            print(f"Loading emotion detector: {EMOTION_MODEL} (CPU)...", flush=True)
            self.feature_extractor = AutoFeatureExtractor.from_pretrained(EMOTION_MODEL)
            self.model = AutoModelForAudioClassification.from_pretrained(EMOTION_MODEL).eval()
            self._torch = torch
            self.available = True
            print("Emotion detector loaded.", flush=True)
        except Exception as exc:  # noqa: BLE001 - never let this break startup
            print(f"Emotion detector unavailable ({exc}); tone will be omitted.", flush=True)
            self.available = False

    def detect(self, audio_np: np.ndarray):
        """Return (label, score) for the top emotion, or None if unavailable /
        too short / errored."""
        if not self.available:
            return None
        try:
            torch = self._torch
            audio = np.asarray(audio_np, dtype=np.float32)[-MAX_SAMPLES:]
            audio = _trim_trailing_silence(audio)

            if len(audio) < MIN_SAMPLES:
                return None

            inputs = self.feature_extractor(
                audio, sampling_rate=SAMPLE_RATE, return_tensors="pt"
            )
            with torch.no_grad():
                logits = self.model(**inputs).logits
                probs = torch.softmax(logits, dim=-1)[0].cpu().numpy()

            id2label = self.model.config.id2label
            order = np.argsort(probs)[::-1]
            # Log the full distribution so we can see close calls vs. real neutral.
            preview = [(_normalize_label(str(id2label[int(i)])), round(float(probs[i]), 2)) for i in order[:3]]
            print(f"[emotion] {preview}", flush=True)

            return _select_label(probs, id2label, NEUTRAL_OVERRIDE_CONF)
        except Exception as exc:  # noqa: BLE001
            print(f"Emotion detection error ({exc}); omitting tone.", flush=True)
            return None
