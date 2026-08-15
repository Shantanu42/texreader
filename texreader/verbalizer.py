"""Convert a pylatexenc math node list to spoken English."""

from pylatexenc.latexwalker import (
    LatexCharsNode, LatexMacroNode, LatexGroupNode,
    LatexMathNode, LatexEnvironmentNode, LatexCommentNode,
    LatexSpecialsNode,
)

# ── Symbol tables ────────────────────────────────────────────────────────────

GREEK = {
    'alpha': 'alpha', 'beta': 'beta', 'gamma': 'gamma', 'delta': 'delta',
    'epsilon': 'epsilon', 'varepsilon': 'epsilon', 'zeta': 'zeta',
    'eta': 'eta', 'theta': 'theta', 'vartheta': 'theta', 'iota': 'iota',
    'kappa': 'kappa', 'lambda': 'lambda', 'mu': 'mu', 'nu': 'nu',
    'xi': 'xi', 'pi': 'pi', 'varpi': 'pi', 'rho': 'rho', 'varrho': 'rho',
    'sigma': 'sigma', 'varsigma': 'sigma', 'tau': 'tau',
    'upsilon': 'upsilon', 'phi': 'phi', 'varphi': 'phi',
    'chi': 'chi', 'psi': 'psi', 'omega': 'omega',
    'Gamma': 'capital gamma', 'Delta': 'capital delta',
    'Theta': 'capital theta', 'Lambda': 'capital lambda',
    'Xi': 'capital xi', 'Pi': 'capital pi', 'Sigma': 'capital sigma',
    'Upsilon': 'capital upsilon', 'Phi': 'capital phi',
    'Psi': 'capital psi', 'Omega': 'capital omega',
}

# Single-character mappings used inside chars strings
# Values that need surrounding spaces get ' word ' treatment in _chars()
CHAR_SYMBOLS = {
    '=': 'equals',
    '<': 'less than',
    '>': 'greater than',
    '+': 'plus',
    '-': 'minus',
    '/': 'over',
    '!': 'factorial',
    '|': 'bar',
    '&': ',',
    "'": 'prime',
    '′': 'prime',
}

# Macro-name → spoken form
MACRO_SYMBOLS = {
    'neq': 'not equals', 'ne': 'not equals',
    'leq': 'less than or equal to', 'le': 'less than or equal to',
    'geq': 'greater than or equal to', 'ge': 'greater than or equal to',
    'll': 'much less than', 'gg': 'much greater than',
    'to': 'to', 'rightarrow': 'to', 'leftarrow': 'from',
    'longrightarrow': 'to', 'longleftarrow': 'from',
    'Rightarrow': 'implies', 'Leftarrow': 'is implied by',
    'Leftrightarrow': 'if and only if', 'iff': 'if and only if',
    'leftrightarrow': 'if and only if',
    'mapsto': 'maps to',
    'in': 'in', 'notin': 'not in', 'ni': 'contains',
    'subset': 'subset of', 'subseteq': 'subset of or equal to',
    'subsetneq': 'proper subset of',
    'supset': 'superset of', 'supseteq': 'superset of or equal to',
    'cup': 'union', 'Cap': 'intersection', 'cap': 'intersection',
    'bigcup': 'union', 'bigcap': 'intersection',
    'setminus': 'minus', 'backslash': 'backslash',
    'forall': 'for all', 'exists': 'there exists',
    'nexists': 'there does not exist', 'neg': 'not',
    'land': 'and', 'lor': 'or', 'wedge': 'and', 'vee': 'or',
    'infty': 'infinity', 'partial': 'partial', 'nabla': 'nabla',
    'cdot': 'times', 'times': 'times', 'div': 'divided by',
    'pm': 'plus or minus', 'mp': 'minus or plus',
    'oplus': 'direct sum', 'otimes': 'tensor product',
    'cdots': 'dot dot dot', 'ldots': 'dot dot dot',
    'vdots': 'vertical dots', 'ddots': 'diagonal dots',
    'sim': 'tilde', 'approx': 'approximately equals',
    'cong': 'congruent to', 'equiv': 'equivalent to',
    'propto': 'proportional to', 'perp': 'perpendicular to',
    'parallel': 'parallel to',
    'emptyset': 'empty set', 'varnothing': 'empty set',
    'ell': 'ell', 'hbar': 'h bar',
    'mid': 'given', 'nmid': 'does not divide',
    'circ': 'composed with', 'bullet': 'times',
    'dagger': 'dagger', 'ddagger': 'double dagger',
    'star': 'star',
    'triangle': 'triangle', 'triangleq': 'defined as',
    'overset': '', 'underset': '',
}

FUNCTIONS = {
    'sin', 'cos', 'tan', 'cot', 'sec', 'csc',
    'arcsin', 'arccos', 'arctan', 'arccot',
    'sinh', 'cosh', 'tanh', 'coth',
    'log', 'ln', 'exp', 'det', 'tr', 'trace',
    'max', 'min', 'sup', 'inf',
    'gcd', 'lcm', 'deg', 'dim', 'ker',
    'arg', 'Re', 'Im', 'sgn', 'sign',
    'rank', 'span', 'diag', 'mod',
}

MATRIX_ENVS = {'pmatrix', 'bmatrix', 'vmatrix', 'Vmatrix', 'matrix', 'smallmatrix'}

# ── Sentinel classes for expanded script nodes ───────────────────────────────

class _Sub:
    __slots__ = ('text',)
    def __init__(self, t): self.text = t

class _Sup:
    __slots__ = ('text',)
    def __init__(self, t): self.text = t

# ── Node expansion ────────────────────────────────────────────────────────────

def _expand_nodes(nodes):
    """Expand LatexCharsNodes: split on unbraced _ and ^ into _Sub/_Sup sentinels."""
    out = []
    for node in (nodes or []):
        if isinstance(node, LatexCharsNode):
            out.extend(_expand_chars(node.chars))
        else:
            out.append(node)
    return out


def _expand_chars(chars):
    """Split a chars string on unbraced _ ^ into separate nodes."""
    result = []
    buf = []
    i = 0
    n = len(chars)
    while i < n:
        ch = chars[i]
        if ch in ('_', '^') and i + 1 < n and chars[i + 1] != '{':
            if buf:
                result.append(_make_chars(''.join(buf)))
                buf = []
            result.append(_Sub(chars[i + 1]) if ch == '_' else _Sup(chars[i + 1]))
            i += 2
        else:
            buf.append(ch)
            i += 1
    if buf:
        result.append(_make_chars(''.join(buf)))
    return result


def _make_chars(s):
    n = LatexCharsNode.__new__(LatexCharsNode)
    n.chars = s
    n.parsing_state = None
    n.pos = n.len = 0
    return n

# ── Public API ────────────────────────────────────────────────────────────────

def verbalize_nodes(nodes, context='math'):
    """Convert a list of LatexNodes to spoken English."""
    if not nodes:
        return ''
    expanded = _expand_nodes(nodes)
    parts = []
    i = 0
    while i < len(expanded):
        node = expanded[i]

        # Braced subscript/superscript:
        # Case 1: LatexCharsNode whose entire content is '_' or '^' + LatexGroupNode
        # Case 2: LatexCharsNode whose content ENDS with '_' or '^' + LatexGroupNode
        if (isinstance(node, LatexCharsNode)
                and node.chars and node.chars[-1] in ('_', '^')
                and i + 1 < len(expanded)
                and isinstance(expanded[i + 1], LatexGroupNode)):
            op = node.chars[-1]
            base_chars = node.chars[:-1]
            if base_chars.strip():
                parts.append(_chars(base_chars))
            inner = verbalize_nodes(expanded[i + 1].nodelist, context).strip()
            parts.append(f'sub {inner}' if op == '_' else _sup(inner))
            i += 2
            continue

        # Sentinel sub/superscript from unbraced form
        if isinstance(node, _Sub):
            parts.append(f'sub {node.text}')
            i += 1
            continue
        if isinstance(node, _Sup):
            parts.append(_sup(node.text))
            i += 1
            continue

        # Big operators: consume following scripts
        if isinstance(node, LatexMacroNode) and node.macroname in (
                'int', 'iint', 'iiint', 'oint', 'sum', 'prod', 'lim',
                'bigoplus', 'bigotimes', 'bigcup', 'bigcap'):
            spoken, i = _bigop(node.macroname, expanded, i + 1, context)
            parts.append(spoken)
            continue

        part = _node(node, expanded, i, context)
        if part is not None:
            parts.append(part)
        i += 1

    return ' '.join(p for p in parts if p.strip())


def verbalize_math_str(latex_str):
    """Verbalize a raw LaTeX math string (without delimiters)."""
    from pylatexenc.latexwalker import LatexWalker
    lw = LatexWalker(latex_str)
    try:
        nodes, _, _ = lw.get_latex_nodes()
    except Exception:
        return latex_str
    return verbalize_nodes(nodes, 'math')

# ── Script helpers ────────────────────────────────────────────────────────────

def _sup(text):
    import re as _re
    t = text.strip()
    if t == '2': return 'squared'
    if t == '3': return 'cubed'
    if t in ('-1', 'minus 1'): return 'inverse'
    if t == 'T': return 'transpose'
    if t == '*': return 'star'
    if t == 'H': return 'Hermitian'
    # Strip outer parens: f^{(n)} → "to the n"
    m = _re.fullmatch(r'\((.+)\)', t)
    if m:
        t = m.group(1)
    # If purely alphanumeric/space/Greek (short), use "to the"
    if _re.fullmatch(r'[\w\s\-]+', t):
        return f'to the {t}'
    return f'to the power {t}'

# ── Node dispatcher ───────────────────────────────────────────────────────────

def _node(node, siblings, idx, context):
    if isinstance(node, LatexCommentNode):
        return None
    if isinstance(node, LatexCharsNode):
        return _chars(node.chars)
    if isinstance(node, LatexGroupNode):
        return verbalize_nodes(node.nodelist, context) or None
    if isinstance(node, LatexMathNode):
        inner = verbalize_nodes(node.nodelist, 'math').strip()
        if not inner:
            return None
        return f'. {inner}.' if node.displaytype == 'display' else inner
    if isinstance(node, LatexMacroNode):
        return _macro(node, siblings, idx, context)
    if isinstance(node, LatexEnvironmentNode):
        return _environment(node, context)
    return None


def _chars(chars):
    """Verbalize a chars string (after expansion, so no unbraced _ ^ remain)."""
    import re as _re
    if not chars.strip():
        return chars if chars else None
    result = []
    i = 0
    while i < len(chars):
        ch = chars[i]
        if ch == '-' and i + 1 < len(chars) and chars[i + 1] == '-':
            result.append(' ')
            i += 2
            continue
        if ch in CHAR_SYMBOLS:
            word = CHAR_SYMBOLS[ch]
            # Pad multi-char replacements with spaces so 'n=0' → 'n equals 0'
            result.append(f' {word} ')
        else:
            result.append(ch)
        i += 1
    text = ''.join(result)
    text = _re.sub(r'[ \t]+', ' ', text)
    return text.strip() or None

# ── Macro handler ─────────────────────────────────────────────────────────────

def _macro(node, siblings, idx, context):
    name = node.macroname

    if name in GREEK:
        return GREEK[name]

    if name in MACRO_SYMBOLS:
        return MACRO_SYMBOLS[name]

    if name in FUNCTIONS:
        return name

    if name == 'frac':
        return _frac(node)

    if name == 'sqrt':
        return _sqrt(node)

    if name in ('left', 'right'):
        return _delim(node)

    if name in ('lvert', 'rvert', 'vert'):
        return None  # handled by \left\lvert ... \right\rvert context

    if name in ('lVert', 'rVert'):
        return None

    if name in ('langle', 'rangle'):
        return None

    if name in ('text', 'mbox', 'mathrm', 'mathit', 'mathbf',
                'mathsf', 'mathtt', 'textbf', 'textit', 'emph', 'textrm'):
        return verbalize_nodes(_first_req(node), 'text')

    if name == 'mathbb':
        inner = verbalize_nodes(_first_req(node), context).strip()
        bb = {'R': 'the reals', 'N': 'the naturals', 'Z': 'the integers',
              'C': 'the complex numbers', 'Q': 'the rationals',
              'E': 'expectation', 'P': 'probability'}
        return bb.get(inner, f'double-struck {inner}')

    if name in ('mathcal', 'mathscr'):
        inner = verbalize_nodes(_first_req(node), context).strip()
        return f'script {inner}'

    if name == 'mathfrak':
        inner = verbalize_nodes(_first_req(node), context).strip()
        return f'fraktur {inner}'

    # Accents / decorators
    DECORATORS = {
        'hat': '{} hat', 'widehat': '{} hat',
        'bar': '{} bar', 'overline': '{} bar',
        'tilde': '{} tilde', 'widetilde': '{} tilde',
        'vec': 'vector {}', 'overrightarrow': 'vector {}',
        'dot': '{} dot', 'ddot': '{} double dot',
        'acute': '{} acute', 'grave': '{} grave',
        'check': '{} check', 'breve': '{} breve',
        'underline': '{}',
    }
    if name in DECORATORS:
        inner = verbalize_nodes(_first_req(node), context).strip()
        return DECORATORS[name].replace('{}', inner)

    # Brackets / norms
    if name == 'norm':
        inner = verbalize_nodes(_first_req(node), context).strip()
        return f'norm of {inner}'
    if name == 'abs':
        inner = verbalize_nodes(_first_req(node), context).strip()
        return f'absolute value of {inner}'

    # Spacing — ignore
    if name in ('quad', 'qquad', 'hspace', 'vspace', ',', ';', ':', '!',
                ' ', 'medspace', 'thinspace', 'thickspace', 'mkern',
                'mspace', 'phantom', 'hphantom', 'vphantom', 'smash'):
        return ' '

    if name == 'not':
        return 'not'

    if name in ('over', 'choose'):
        # \over is an old-style fraction — handled in context
        return 'over'

    # Brackets
    if name == 'binom':
        top = verbalize_nodes(_first_req(node), context).strip()
        den = verbalize_nodes(_nth_req(node, 1), context).strip()
        return f'{top} choose {den}'

    # \operatorname{name}
    if name == 'operatorname':
        inner = verbalize_nodes(_first_req(node), 'text').strip()
        return inner

    # Fallback: try to get content
    inner = _first_req(node)
    if inner:
        return verbalize_nodes(inner, context) or None

    return None

# ── Big operators ─────────────────────────────────────────────────────────────

def _bigop(name, expanded, start, context):
    """Consume scripts after a big operator and return (spoken, new_index)."""
    sub_text = sup_text = None
    i = start
    while i < len(expanded):
        nx = expanded[i]
        # Braced script
        if (isinstance(nx, LatexCharsNode) and nx.chars in ('_', '^')
                and i + 1 < len(expanded)
                and isinstance(expanded[i + 1], LatexGroupNode)):
            st = verbalize_nodes(expanded[i + 1].nodelist, context).strip()
            if nx.chars == '_' and sub_text is None:
                sub_text = st
            elif nx.chars == '^' and sup_text is None:
                sup_text = st
            i += 2
            continue
        # Unbraced script
        if isinstance(nx, _Sub) and sub_text is None:
            sub_text = nx.text
            i += 1
            continue
        if isinstance(nx, _Sup) and sup_text is None:
            sup_text = nx.text
            i += 1
            continue
        break

    prefix = {
        'int': 'integral', 'iint': 'double integral',
        'iiint': 'triple integral', 'oint': 'contour integral',
        'oiint': 'surface integral',
        'sum': 'sum', 'prod': 'product',
        'bigoplus': 'direct sum', 'bigotimes': 'tensor product',
        'bigcup': 'union', 'bigcap': 'intersection',
    }.get(name, name)

    if name == 'lim':
        if sub_text:
            spoken_sub = sub_text.replace(' to ', ' approaches ').replace('to', 'approaches')
            spoken = f'limit as {spoken_sub}, of'
        else:
            spoken = 'limit of'
    elif name in ('int', 'iint', 'iiint', 'oint', 'oiint'):
        if sub_text and sup_text:
            spoken = f'{prefix} from {sub_text} to {sup_text}, of'
        elif sub_text:
            spoken = f'{prefix} from {sub_text}, of'
        else:
            spoken = f'{prefix} of'
    else:  # sum, prod, bigcup, etc.
        if sub_text and sup_text:
            spoken = f'{prefix} from {sub_text} to {sup_text}, of'
        elif sub_text:
            spoken = f'{prefix} over {sub_text}, of'
        else:
            spoken = f'{prefix} of'

    return spoken, i

# ── Fraction ──────────────────────────────────────────────────────────────────

def _frac(node):
    num_nodes = _first_req(node)
    den_nodes = _nth_req(node, 1)
    num = verbalize_nodes(num_nodes, 'math').strip()
    den = verbalize_nodes(den_nodes, 'math').strip()

    # Partial derivative
    if _has_macro(num_nodes, 'partial') and _has_macro(den_nodes, 'partial'):
        return f'{num} over {den}'
    # d/dx style
    if num.strip() == 'd' and den.startswith('d'):
        return f'd by {den}'

    simple = _is_simple(num_nodes) and _is_simple(den_nodes)
    return f'{num} over {den}' if simple else f'the fraction {num}, over {den}'


def _has_macro(nodes, name):
    for n in (nodes or []):
        if isinstance(n, LatexMacroNode) and n.macroname == name:
            return True
    return False


def _is_simple(nodes, max_tokens=3):
    return sum(1 for n in (nodes or [])
               if not isinstance(n, LatexCommentNode)
               and not (isinstance(n, LatexCharsNode) and not n.chars.strip())
               ) <= max_tokens

# ── Square root ───────────────────────────────────────────────────────────────

def _sqrt(node):
    # argspec for \sqrt is '[{' — optional then required
    opt = _nth_req_or_opt(node, is_opt=True)
    arg = _first_req(node)
    inner = verbalize_nodes(arg, 'math').strip()
    if opt:
        n = verbalize_nodes(opt, 'math').strip()
        if n == '3': return f'cube root of {inner}'
        return f'the {n}-th root of {inner}'
    return f'square root of {inner}'

# ── Delimiter ─────────────────────────────────────────────────────────────────

def _delim(node):
    """Handle \left and \right — the delimiter char is the first arg."""
    # delimiter char follows as a chars or macro in argnlist
    if node.nodeargd and node.nodeargd.argnlist:
        for arg in node.nodeargd.argnlist:
            if isinstance(arg, LatexCharsNode):
                d = arg.chars.strip()
                if d in ('|',):
                    return '|'
                if d == '.':
                    return None  # \right. is a null delimiter
            if isinstance(arg, LatexMacroNode):
                if arg.macroname in ('lvert', 'rvert', 'vert'):
                    return '|'
                if arg.macroname in ('lVert', 'rVert'):
                    return '||'
                if arg.macroname == 'langle':
                    return 'angle bracket'
                if arg.macroname == 'rangle':
                    return 'close angle bracket'
    return None

# ── Environment handler ───────────────────────────────────────────────────────

def _environment(node, context):
    env = node.environmentname

    if env in MATRIX_ENVS:
        return _matrix(node)

    if env == 'cases':
        return _cases(node)

    if env in ('equation', 'equation*', 'align', 'align*', 'gather', 'gather*',
               'multline', 'multline*', 'flalign', 'flalign*',
               'alignat', 'alignat*', 'eqnarray', 'eqnarray*'):
        inner = verbalize_nodes(node.nodelist, 'math').strip()
        return f'. {inner}.' if inner else None

    return verbalize_nodes(node.nodelist, context) or None

# ── Matrix ────────────────────────────────────────────────────────────────────

def _matrix(node):
    rows = _split_rows(node.nodelist)
    spoken_rows = []
    for row in rows:
        cols = _split_cols(row)
        spoken_rows.append(', '.join(
            verbalize_nodes(c, 'math').strip() for c in cols))
    if len(spoken_rows) == 1:
        return f'the matrix {spoken_rows[0]}'
    return 'the matrix with rows: ' + '; '.join(spoken_rows)


def _cases(node):
    rows = _split_rows(node.nodelist)
    parts = []
    for row in rows:
        cols = _split_cols(row)
        if len(cols) == 2:
            val = verbalize_nodes(cols[0], 'math').strip()
            cond = verbalize_nodes(cols[1], 'math').strip()
            parts.append(f'{val} if {cond}')
        else:
            parts.append(verbalize_nodes(row, 'math').strip())
    return '; or '.join(parts)


def _split_rows(nodes):
    rows, cur = [], []
    for n in (nodes or []):
        if isinstance(n, LatexMacroNode) and n.macroname == '\\':
            rows.append(cur); cur = []
        else:
            cur.append(n)
    if cur:
        rows.append(cur)
    return [r for r in rows if any(
        not (isinstance(x, LatexCharsNode) and not x.chars.strip()) for x in r)]


def _split_cols(nodes):
    groups, cur = [], []
    for n in (nodes or []):
        # pylatexenc emits '&' as a specials node, not as chars, so this is
        # the case that actually fires for matrices and cases blocks.
        if isinstance(n, LatexSpecialsNode) and n.specials_chars.strip() == '&':
            groups.append(cur)
            cur = []
        elif isinstance(n, LatexCharsNode) and '&' in n.chars:
            parts = n.chars.split('&')
            cur.append(_make_chars(parts[0]))
            groups.append(cur)
            for p in parts[1:-1]:
                groups.append([_make_chars(p)])
            cur = [_make_chars(parts[-1])]
        else:
            cur.append(n)
    groups.append(cur)
    return groups

# ── Argument helpers ──────────────────────────────────────────────────────────

def _first_req(node):
    """Nodelist of first required (curly-brace) argument."""
    if not node.nodeargd:
        return []
    for arg in (node.nodeargd.argnlist or []):
        if isinstance(arg, LatexGroupNode):
            return arg.nodelist or []
    return []


def _nth_req(node, n):
    """Nodelist of nth required argument (0-indexed among required args)."""
    if not node.nodeargd:
        return []
    count = 0
    for arg in (node.nodeargd.argnlist or []):
        if isinstance(arg, LatexGroupNode):
            if count == n:
                return arg.nodelist or []
            count += 1
    return []


def _nth_req_or_opt(node, is_opt=False):
    """Return nodelist of first optional bracket argument, or None."""
    if not node.nodeargd:
        return None
    for arg in (node.nodeargd.argnlist or []):
        if arg is None:
            continue
        if is_opt and isinstance(arg, LatexGroupNode) and getattr(arg, 'delimiters', None) == ('[', ']'):
            return arg.nodelist or []
        if is_opt and hasattr(arg, 'delimiters') and getattr(arg, 'delimiters', ('', ''))[0] == '[':
            return arg.nodelist or []
    return None
