"""Unit tests for the math-to-English heuristics.

These drive verbalize_math_str, the public string-in/string-out entry point.
The heuristics here are the whole point of the project, so they are pinned
against accidental change.
"""

import pytest

from texreader import verbalize_math_str


def spoken(latex):
    """Verbalize and normalize whitespace, so tests assert wording not spacing."""
    return ' '.join(verbalize_math_str(latex).split())


# ---------------------------------------------------------------- superscripts

@pytest.mark.parametrize('latex, expected', [
    ('x^2', 'x squared'),
    ('x^3', 'x cubed'),
    ('A^{-1}', 'A inverse'),
    ('A^T', 'A transpose'),
    ('A^*', 'A star'),
    ('A^H', 'A Hermitian'),
    ('x^n', 'x to the n'),
])
def test_superscript_special_cases(latex, expected):
    assert spoken(latex) == expected


def test_derivative_order_drops_parens():
    # f^{(n)} is an n-th derivative, not "f to the open paren n close paren".
    assert '(' not in spoken('f^{(n)}')


# ------------------------------------------------------------------ subscripts

def test_subscript():
    assert spoken('x_0') == 'x sub 0'


def test_unbraced_scripts_in_a_run():
    # pylatexenc leaves _ and ^ inside chars nodes; they must still be split.
    assert spoken('x_1^2') == 'x sub 1 squared'


# ------------------------------------------------------------- big operators

def test_integral_with_limits():
    assert spoken(r'\int_a^b f(x) dx') == 'integral from a to b, of f(x) dx'


def test_sum_to_infinity():
    assert spoken(r'\sum_{n=0}^{\infty} x^n') == \
        'sum from n equals 0 to infinity, of x to the n'


def test_limit_reads_as_approaches():
    assert spoken(r'\lim_{h \to 0} f(h)') == 'limit as h approaches 0, of f(h)'


# ------------------------------------------------------------------ fractions

def test_short_fraction_is_over():
    assert spoken(r'\frac{1}{3}') == '1 over 3'


def test_structurally_complex_fraction_is_spelled_out():
    # Complex operands need "the fraction ..., over ..." to stay unambiguous.
    out = spoken(r'\frac{\alpha + \beta + \gamma + \delta}{2}')
    assert out.startswith('the fraction') and ', over 2' in out


def test_is_simple_counts_nodes_not_length():
    # Documents a known limitation: _is_simple counts AST nodes, and a long run
    # of plain characters is a single node, so this reads as "... over h" with
    # no audible cue for where the numerator ends.
    assert spoken(r'\frac{f(x_0 + h) - f(x_0)}{h}') == \
        'f(x sub 0 plus h) minus f(x sub 0 ) over h'


def test_derivative_fraction():
    assert 'd by dx' in spoken(r'\frac{d}{dx} f(x)')


# ------------------------------------------------------------------- structure

def test_sqrt():
    assert spoken(r'\sqrt{x}') == 'square root of x'


def test_matrix_separates_rows_and_columns():
    # '&' arrives as a specials node, not chars; column splitting must see it.
    assert spoken(r'\begin{pmatrix} a & b \\ c & d \end{pmatrix}') == \
        'the matrix with rows: a, b; c, d'


def test_single_row_matrix():
    assert spoken(r'\begin{bmatrix} 1 & 2 & 3 \end{bmatrix}') == 'the matrix 1, 2, 3'


def test_cases_reads_value_then_condition():
    assert spoken(r'\begin{cases} 1 & x > 0 \\ 0 & x \le 0 \end{cases}') == \
        '1 if x greater than 0; or 0 if x less than or equal to 0'


# --------------------------------------------------------------------- symbols

@pytest.mark.parametrize('latex, expected', [
    (r'\alpha', 'alpha'),
    (r'\Sigma', 'capital sigma'),
    (r'\mathbb{R}', 'the reals'),
    (r'\infty', 'infinity'),
    (r'\mid', 'given'),
    (r'\vec{v}', 'vector v'),
])
def test_symbols(latex, expected):
    assert spoken(latex) == expected


def test_greek_in_context():
    assert spoken(r'\lambda x') == 'lambda x'


# -------------------------------------------------------------------- robustness

@pytest.mark.parametrize('latex', ['', '   ', r'\frac{1', 'x^', r'\unknownmacro'])
def test_malformed_input_does_not_raise(latex):
    # The web layer relies on this: bad input degrades, it does not explode.
    assert isinstance(verbalize_math_str(latex), str)
