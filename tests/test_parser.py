"""Tests for document parsing and segmentation."""

import re
from pathlib import Path

import pytest

from texreader import (
    parse_tex, parse_tex_segments, parse_tex_string, segments_to_text,
)

FIXTURES = Path(__file__).parent / 'fixtures'
SAMPLE = FIXTURES / 'test.tex'


@pytest.fixture(scope='module')
def source():
    return SAMPLE.read_text(encoding='utf-8')


@pytest.fixture(scope='module')
def segments(source):
    return parse_tex_segments(source)


def norm(text):
    return ' '.join(text.split())


# ------------------------------------------------------------ regression guard

def test_matches_golden_output():
    """The spoken text for the sample document must not drift."""
    golden = (FIXTURES / 'golden.txt').read_text(encoding='utf-8')
    assert norm(parse_tex(SAMPLE)) == norm(golden)


def test_no_stray_double_periods_before_headings():
    """Pre-refactor output said "finite.. Section:"; sentence joining fixed it."""
    assert '.. Section' not in parse_tex(SAMPLE)


def test_string_and_file_entry_points_agree(source):
    assert parse_tex_string(source) == parse_tex(SAMPLE)


def test_segments_flatten_to_the_same_text(source, segments):
    assert segments_to_text(segments) == parse_tex_string(source)


# ------------------------------------------------------------------- segments

def test_segments_are_produced(segments):
    assert len(segments) > 10


def test_ids_are_sequential(segments):
    assert [s['id'] for s in segments] == list(range(len(segments)))


def test_every_segment_has_speakable_text(segments):
    assert all(s['text'].strip() for s in segments)


def test_positions_slice_back_to_the_original_source(source, segments):
    for seg in segments:
        if seg['latex'] is not None:
            assert source[seg['pos']:seg['pos'] + seg['len']] == seg['latex']


def test_headings_are_their_own_segments(segments):
    headings = [s['text'] for s in segments if s['kind'] == 'heading']
    assert '. Section: Introduction.' in headings
    assert '. Subsection: Taylor Series.' in headings


def test_display_math_is_atomic(segments):
    """A display equation is one unit; it must never be split across segments."""
    display = [s for s in segments if s['kind'] == 'display_math']
    assert len(display) == 4
    integral = [s for s in display if 'integral from a to b' in s['text']]
    assert len(integral) == 1
    assert 'equals F(b) minus F(a)' in integral[0]['text']


def test_inline_math_stays_inside_its_sentence(segments):
    """Splitting inline math out would chop the sentence into separate utterances."""
    match = [s for s in segments if s['text'].startswith('Let f:')]
    assert len(match) == 1
    assert match[0]['kind'] == 'text'
    assert match[0]['has_math'] is True
    assert match[0]['text'] == 'Let f: the reals to the reals be a continuous function.'


def test_sentences_are_not_fragmented(segments):
    """Guards against regressing to one segment per phrase around inline math."""
    prose = [s for s in segments if s['kind'] == 'text']
    assert all(len(s['text'].split()) >= 3 for s in prose)


def test_math_segments_carry_their_source(segments):
    eq = next(s for s in segments if 'integral from a to b' in s['text'])
    assert r'\int_a^b' in eq['latex']


# -------------------------------------------------------------------- preamble

def test_preamble_is_ignored():
    text = parse_tex_string(
        r'\documentclass{article}\usepackage{amsmath}'
        r'\begin{document}Hello.\end{document}')
    assert 'documentclass' not in text
    assert 'Hello' in text


def test_fragment_without_document_environment_still_parses():
    """The web app's main use case: a pasted snippet, not a whole document."""
    text = parse_tex_string(r'The value $x^2$ is positive.')
    assert 'x squared' in text


def test_positions_account_for_stripped_preamble():
    src = r'\documentclass{article}\begin{document}$x^2$\end{document}'
    seg = parse_tex_segments(src)[0]
    assert src[seg['pos']:seg['pos'] + seg['len']] == seg['latex']
    assert '$x^2$' in seg['latex']


# ------------------------------------------------------------------ structures

def test_theorem_environment_gets_a_label():
    segs = parse_tex_segments(
        r'\begin{theorem}Every group is a set.\end{theorem}')
    assert any(s['kind'] == 'label' and 'Theorem' in s['text'] for s in segs)


def test_itemize_items_are_read():
    text = parse_tex_string(
        r'\begin{itemize}\item First one.\item Second one.\end{itemize}')
    assert 'First one' in text and 'Second one' in text


def test_skipped_environments_are_dropped():
    text = parse_tex_string(
        r'Before. \begin{verbatim}raw junk\end{verbatim} After.')
    assert 'raw junk' not in text
    assert 'Before' in text and 'After' in text


def test_citations_and_labels_are_dropped():
    text = parse_tex_string(r'As shown\cite{knuth1984}\label{eq:1}, it holds.')
    assert 'knuth' not in text and 'eq:1' not in text


# ------------------------------------------------------------------ robustness

@pytest.mark.parametrize('src', [
    '',
    '   \n  ',
    r'\frac{1',
    r'\begin{document}',
    r'\begin{equation} x = \end{equation}',
    'plain text with no latex at all',
])
def test_malformed_input_does_not_raise(src):
    segments = parse_tex_segments(src)
    assert isinstance(segments, list)
    assert isinstance(segments_to_text(segments), str)


def test_empty_source_yields_no_segments():
    assert parse_tex_segments('') == []


def test_unicode_survives():
    assert 'café' in parse_tex_string('A café in Paris.')
