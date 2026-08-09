import numpy as np
import pytest

from app.models.emotion_detector import (
    SAMPLE_RATE,
    EmotionDetector,
    _normalize_label,
    _select_label,
    _trim_trailing_silence,
)


class TestTrimTrailingSilence:
    def test_trims_trailing_near_silence(self):
        voice = np.full(1000, 0.5, dtype=np.float32)
        silence = np.zeros(SAMPLE_RATE, dtype=np.float32)  # 1s of trailing dead air
        audio = np.concatenate([voice, silence])

        trimmed = _trim_trailing_silence(audio)

        # Keeps the voiced part plus a small pad, drops the bulk of the silence.
        assert len(trimmed) < len(audio)
        assert len(trimmed) >= 1000

    def test_leaves_all_voiced_audio_untouched(self):
        audio = np.full(2000, 0.8, dtype=np.float32)
        trimmed = _trim_trailing_silence(audio)
        assert len(trimmed) == len(audio)

    def test_all_silence_returns_unchanged(self):
        audio = np.zeros(500, dtype=np.float32)
        trimmed = _trim_trailing_silence(audio)
        assert len(trimmed) == len(audio)

    def test_empty_array_does_not_crash(self):
        audio = np.array([], dtype=np.float32)
        assert len(_trim_trailing_silence(audio)) == 0


class TestNormalizeLabel:
    @pytest.mark.parametrize(
        "raw,expected",
        [
            ("hap", "happy"),
            ("ANG", "angry"),
            ("neu", "neutral"),
            ("Sad", "sad"),
            ("fear", "fearful"),
        ],
    )
    def test_known_abbreviations_map_to_plain_words(self, raw, expected):
        assert _normalize_label(raw) == expected

    def test_unknown_label_passes_through_lowercased(self):
        assert _normalize_label("Bored") == "bored"


class TestSelectLabel:
    ID2LABEL = {0: "neu", 1: "hap", 2: "ang"}

    def test_confident_non_neutral_top_wins_outright(self):
        probs = np.array([0.1, 0.8, 0.1])
        label, score = _select_label(probs, self.ID2LABEL, neutral_override_conf=0.3)
        assert label == "happy"
        assert score == pytest.approx(0.8)

    def test_neutral_top_overridden_by_confident_runner_up(self):
        probs = np.array([0.5, 0.45, 0.05])
        label, score = _select_label(probs, self.ID2LABEL, neutral_override_conf=0.3)
        assert label == "happy"
        assert score == pytest.approx(0.45)

    def test_neutral_top_kept_when_runner_up_not_confident_enough(self):
        probs = np.array([0.7, 0.2, 0.1])
        label, score = _select_label(probs, self.ID2LABEL, neutral_override_conf=0.3)
        assert label == "neutral"
        assert score == pytest.approx(0.7)

    def test_single_class_never_attempts_an_override(self):
        probs = np.array([1.0])
        label, score = _select_label(probs, {0: "neu"}, neutral_override_conf=0.3)
        assert label == "neutral"
        assert score == pytest.approx(1.0)


class TestEmotionDetectorSafeFallback:
    def test_detect_returns_none_when_model_unavailable(self):
        detector = EmotionDetector()  # load() never called -> available stays False
        assert detector.available is False
        assert detector.detect(np.zeros(SAMPLE_RATE, dtype=np.float32)) is None
