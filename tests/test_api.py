"""Tests for the HTTP API."""

import pytest
from fastapi.testclient import TestClient

from web.app import app, MAX_SOURCE_CHARS

client = TestClient(app)


def test_health():
    res = client.get('/api/health')
    assert res.status_code == 200
    assert res.json() == {'status': 'ok'}


def test_index_is_served():
    res = client.get('/')
    assert res.status_code == 200
    assert 'texreader' in res.text


def test_static_assets_are_served():
    for path in ('/app.js', '/style.css'):
        assert client.get(path).status_code == 200


# ------------------------------------------------------------------ verbalize

def test_verbalize_returns_segments_and_text():
    res = client.post('/api/verbalize',
                      json={'source': r'The value $x^2$ is positive.'})
    assert res.status_code == 200

    body = res.json()
    assert 'x squared' in body['text']
    assert len(body['segments']) == 1

    seg = body['segments'][0]
    assert set(seg) == {'id', 'kind', 'text', 'latex', 'pos', 'len', 'has_math'}
    assert seg['has_math'] is True


def test_verbalize_handles_a_full_document():
    res = client.post('/api/verbalize', json={'source': r"""
        \documentclass{article}
        \begin{document}
        \section{Intro}
        Consider $\int_0^1 x^2\, dx = \frac{1}{3}$.
        \end{document}
    """})
    assert res.status_code == 200

    kinds = {s['kind'] for s in res.json()['segments']}
    assert 'heading' in kinds


def test_segment_ids_are_sequential():
    res = client.post('/api/verbalize', json={'source': r"""
        \section{One} First sentence. Second sentence.
        \[ x = 1 \]
        \section{Two} Third sentence.
    """})
    segments = res.json()['segments']
    assert [s['id'] for s in segments] == list(range(len(segments)))


def test_malformed_latex_degrades_instead_of_failing():
    """A parse failure must never surface as a 500."""
    res = client.post('/api/verbalize', json={'source': r'\frac{1 \begin{x}'})
    assert res.status_code == 200
    assert isinstance(res.json()['segments'], list)


def test_empty_source_is_accepted():
    res = client.post('/api/verbalize', json={'source': ''})
    assert res.status_code == 200
    assert res.json()['segments'] == []


def test_oversized_source_is_rejected():
    res = client.post('/api/verbalize',
                      json={'source': 'x' * (MAX_SOURCE_CHARS + 1)})
    assert res.status_code == 422


def test_missing_field_is_rejected():
    assert client.post('/api/verbalize', json={}).status_code == 422


# ------------------------------------------------------------- verbalize-math

@pytest.mark.parametrize('latex, expected', [
    (r'x^2', 'x squared'),
    (r'\frac{1}{3}', '1 over 3'),
    (r'\sum_{n=0}^{\infty} x^n', 'sum from n equals 0 to infinity, of x to the n'),
])
def test_verbalize_math(latex, expected):
    res = client.post('/api/verbalize-math', json={'latex': latex})
    assert res.status_code == 200
    assert ' '.join(res.json()['text'].split()) == expected


def test_verbalize_math_survives_garbage():
    res = client.post('/api/verbalize-math', json={'latex': r'\frac{'})
    assert res.status_code == 200
