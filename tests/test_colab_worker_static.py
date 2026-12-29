from pathlib import Path


def test_colab_worker_exists_and_has_expected_contract():
    worker = Path(__file__).resolve().parents[1] / 'colab_worker.py'
    source = worker.read_text(encoding='utf-8')
    assert 'cineai_colab_jobs' in source
    assert 'InferenceClient' in source
    assert 'HF_TOKEN' in source
    assert 'DATABASE_URL' in source
