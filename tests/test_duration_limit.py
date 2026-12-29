from pathlib import Path

import pytest

from cineai.duration import validate_video_duration


@pytest.mark.parametrize("seconds", [3, 5, 8, 10])
def test_allowed_video_durations(seconds):
    assert validate_video_duration(seconds) == seconds


@pytest.mark.parametrize("seconds", [0, 1, 2, 11, 30, 600])
def test_rejects_durations_outside_limit(seconds):
    with pytest.raises(ValueError, match="between 3 and 10 seconds"):
        validate_video_duration(seconds)


def test_gpu_worker_schema_has_ten_second_cap():
    source = (Path(__file__).parents[1] / "gpu-worker" / "main.py").read_text()
    assert "target_seconds: int = Field(default=5, ge=3, le=10)" in source


def test_streamlit_duration_picker_has_no_long_form_choices():
    source = (Path(__file__).parents[1] / "app.py").read_text()
    assert '["3 seconds", "5 seconds", "8 seconds", "10 seconds"]' in source
    assert '"30 minutes"' not in source
