import math

import numpy as np
import pytest

from app.models.turn_detector import TurnDetector, _normalize_probability


class TestNormalizeProbability:
    @pytest.mark.parametrize("value", [0.0, 0.5, 1.0, 0.73])
    def test_in_range_values_pass_through_unchanged(self, value):
        assert _normalize_probability(value) == value

    def test_negative_logit_is_squashed_via_sigmoid(self):
        result = _normalize_probability(-2.0)
        assert result == pytest.approx(1.0 / (1.0 + math.exp(2.0)))
        assert 0.0 <= result <= 1.0

    def test_large_positive_logit_is_squashed_toward_one(self):
        result = _normalize_probability(5.0)
        assert result == pytest.approx(1.0 / (1.0 + math.exp(-5.0)))
        assert result > 0.99


class TestTurnDetectorSafeFallback:
    def test_complete_probability_returns_none_when_model_unavailable(self):
        detector = TurnDetector()  # load() never called -> available stays False
        assert detector.available is False
        assert detector.complete_probability(np.zeros(16000, dtype=np.float32)) is None
