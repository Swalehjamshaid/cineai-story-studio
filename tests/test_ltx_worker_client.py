from pathlib import Path
import pytest

from cineai.engines.ltx_worker_client import render_on_ltx_worker


def test_ltx_client_rejects_duration_outside_product_limit(tmp_path):
    with pytest.raises(ValueError):
        render_on_ltx_worker({}, tmp_path / "x.mp4", 11)


def test_ltx_client_requires_worker_configuration(tmp_path, monkeypatch):
    monkeypatch.delenv("CINEAI_LTX_WORKER_URL", raising=False)
    monkeypatch.delenv("CINEAI_LTX_TOKEN", raising=False)
    with pytest.raises(RuntimeError, match="CINEAI_LTX_WORKER_URL"):
        render_on_ltx_worker({}, tmp_path / "x.mp4", 5)
