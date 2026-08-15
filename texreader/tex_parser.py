"""Parse a .tex document into a sequence of spoken text segments."""

import re
from pylatexenc.latexwalker import (
    LatexWalker, LatexCharsNode, LatexMacroNode, LatexGroupNode,
    LatexMathNode, LatexEnvironmentNode, LatexCommentNode,
)
from .verbalizer import verbalize_nodes

MATH_ENVS = {
    'equation', 'equation*', 'align', 'align*', 'gather', 'gather*',
    'multline', 'multline*', 'flalign', 'flalign*', 'alignat', 'alignat*',
    'eqnarray', 'eqnarray*', 'math', 'displaymath',
}

SKIP_MACROS = {
    'label', 'tag', 'nonumber', 'pagebreak', 'clearpage', 'newpage',
    'tableofcontents', 'listoffigures', 'listoftables',
    'usepackage', 'documentclass', 'newcommand', 'renewcommand',
    'setcounter', 'addtocounter', 'newtheorem', 'theoremstyle',
    'bibliographystyle', 'bibliography',
    'vspace', 'hspace', 'vskip', 'hskip',
    'includegraphics', 'input', 'include',
}

SKIP_ENVS = {
    'figure', 'table', 'tikzpicture', 'pgfpicture',
    'verbatim', 'lstlisting', 'minted',
}

INLINE_TEXT_MACROS = {
    'textbf', 'textit', 'emph', 'textrm', 'texttt', 'textsc',
    'underline', 'mbox', 'text',
}

THEOREM_ENVS = {
    'theorem', 'lemma', 'proposition', 'corollary',
    'definition', 'remark', 'example', 'proof',
}

# Sentence boundary: terminal punctuation followed by space, or a blank line.
_SENTENCE_SPLIT = re.compile(r'(?<=[.!?])\s+|\n\s*\n')
_BLANK_LINE = re.compile(r'\n\s*\n')

# Segments that always stand alone rather than joining the surrounding prose.
_STANDALONE = {'heading', 'display_math', 'label'}


# ---------------------------------------------------------------- public API

def parse_tex_segments(source):
    """Parse LaTeX source into an ordered list of spoken segments.

    Each segment is a dict:
        id       -- stable index, used by the frontend as a DOM id
        kind     -- 'heading' | 'text' | 'display_math' | 'label' | 'sep'
        text     -- spoken English, the string handed to a speech synthesizer
        latex    -- the original source slice this segment came from
        pos      -- offset into the *original* source string
        len      -- length of the source slice
        has_math -- whether a 'text' segment contains inline math

    A segment is one sentence, one display equation, or one heading. Inline
    math stays *inside* its sentence: splitting it out would make each phrase
    a separate utterance, and the pause between utterances turns a sentence
    with symbols in it into badly chopped speech.

    'sep' segments carry only punctuation. They matter for joining the flat
    text but should not be rendered or spoken individually.
    """
    content, offset = _strip_preamble(source)

    lw = LatexWalker(content)
    try:
        nodes, _, _ = lw.get_latex_nodes()
    except Exception:
        # Last resort: strip commands and return the raw prose as one blob.
        text = _fallback_strip(content)
        if not text:
            return []
        return _number([{'id': 0, 'kind': 'text', 'text': text,
                         'latex': content, 'pos': offset,
                         'len': len(content), 'has_math': False}])

    atoms = []
    _walk(nodes, atoms, content, offset)
    return _number(_group_sentences(atoms, content, offset))


def segments_to_text(segments):
    """Flatten segments from parse_tex_segments into one spoken string."""
    return _join_segments([s['text'] for s in segments])


def parse_tex_string(source):
    """Convert LaTeX source to a single spoken English string."""
    return segments_to_text(parse_tex_segments(source))


def parse_tex(filepath):
    """Read a .tex file and return a spoken English string."""
    with open(filepath, 'r', encoding='utf-8') as f:
        return parse_tex_string(f.read())


# ------------------------------------------------------------------ internals

def _strip_preamble(source):
    """Drop everything outside \\begin{document}...\\end{document}.

    Returns (content, offset) where offset is how far into `source` content
    starts, so segment positions can be reported against the original string.
    """
    content = source
    offset = 0

    begin = re.search(r'\\begin\s*\{document\}', content)
    if begin:
        offset = begin.end()
        content = content[begin.end():]

    end = re.search(r'\\end\s*\{document\}', content)
    if end:
        content = content[:end.start()]

    return content, offset


def _group_sentences(atoms, content, off):
    """Merge prose and inline-math atoms into one segment per sentence.

    Headings and display equations stand alone; everything else accumulates
    until an atom ends in terminal punctuation.
    """
    out = []
    buf = []

    def flush():
        if not buf:
            return
        text = _join_segments([a['text'] for a in buf])
        if text:
            start = min(a['pos'] for a in buf)
            end = max(a['pos'] + a['len'] for a in buf)
            out.append({
                'id': 0,
                'kind': 'text' if re.search(r'\w', text) else 'sep',
                'text': text,
                'latex': content[start - off:end - off] or None,
                'pos': start,
                'len': end - start,
                'has_math': any(a['kind'] == 'math' for a in buf),
            })
        buf.clear()

    for atom in atoms:
        if atom['kind'] in _STANDALONE:
            flush()
            out.append(atom)
            continue
        buf.append(atom)
        if atom['kind'] != 'math' and re.search(r'[.!?]["\')\]]*$', atom['text']):
            flush()
    flush()
    return out


def _number(segments):
    """Assign ids and drop anything with no speakable content."""
    out = []
    for seg in segments:
        if not seg['text'].strip():
            continue
        seg['id'] = len(out)
        out.append(seg)
    return out


def _emit(out, kind, text, node=None, off=0, latex=None):
    text = (text or '').strip()
    if not text:
        return
    # A segment of pure punctuation still shapes the joined text, but there is
    # nothing to say or highlight, so mark it for the frontend to skip.
    if kind == 'text' and not re.search(r'\w', text):
        kind = 'sep'
    out.append({
        'id': 0,
        'kind': kind,
        'text': text,
        'latex': latex,
        'pos': (node.pos + off) if node is not None else off,
        'len': node.len if node is not None else 0,
        'has_math': kind in ('math', 'display_math'),
    })


def _source_of(node, content, off):
    """Original source slice for a node, or None if positions are unavailable."""
    pos, length = getattr(node, 'pos', None), getattr(node, 'len', None)
    if pos is None or length is None:
        return None
    return content[pos:pos + length]


def _walk(nodes, out, content, off):
    for node in (nodes or []):
        _node(node, out, content, off)


def _text_of(nodes, content, off):
    """Collect nodes into a single string (for macro arguments, not segments)."""
    tmp = []
    _walk(nodes, tmp, content, off)
    return _join_segments([s['text'] for s in tmp])


def _node(node, out, content, off):
    if isinstance(node, LatexCommentNode):
        return

    if isinstance(node, LatexCharsNode):
        _chars(node, out, off)
        return

    if isinstance(node, LatexGroupNode):
        _walk(node.nodelist, out, content, off)
        return

    if isinstance(node, LatexMathNode):
        inner = verbalize_nodes(node.nodelist, 'math').strip()
        if not inner:
            return
        display = node.displaytype == 'display'
        _emit(out, 'display_math' if display else 'math',
              f'. {inner}.' if display else inner,
              node=node, off=off, latex=_source_of(node, content, off))
        return

    if isinstance(node, LatexMacroNode):
        _macro(node, out, content, off)
        return

    if isinstance(node, LatexEnvironmentNode):
        _environment(node, out, content, off)


def _chars(node, out, off):
    """Emit one prose atom per sentence, tracking each one's source offset.

    Splitting the raw string (rather than a normalized copy) is what keeps
    pos/len accurate per sentence instead of per paragraph.
    """
    raw = node.chars
    if not raw.strip():
        return

    base = (getattr(node, 'pos', None) or 0) + off
    start = 0
    for m in _SENTENCE_SPLIT.finditer(raw):
        _chars_atom(out, raw, start, m.start(), base,
                    paragraph_end=bool(_BLANK_LINE.search(m.group())))
        start = m.end()
    _chars_atom(out, raw, start, len(raw), base, paragraph_end=False)


def _chars_atom(out, raw, i, j, base, paragraph_end):
    text = re.sub(r'\s+', ' ', raw[i:j]).strip()
    # A blank line ends a paragraph; spoken, that is a full stop.
    if paragraph_end:
        text += '.'
    if not text:
        return
    out.append({
        'id': 0,
        'kind': 'sep' if not re.search(r'\w', text) else 'text',
        'text': text,
        'latex': None,
        'pos': base + i,
        'len': j - i,
    })


def _macro(node, out, content, off):
    name = node.macroname

    if name in SKIP_MACROS or name in ('cite', 'ref', 'begin'):
        return

    latex = _source_of(node, content, off)

    def heading(fmt):
        inner = _get_arg_text(node, content, off)
        _emit(out, 'heading', fmt.format(inner), node=node, off=off, latex=latex)

    if name in ('section', 'section*'):
        return heading('. Section: {}.')
    if name in ('subsection', 'subsection*'):
        return heading('. Subsection: {}.')
    if name in ('subsubsection', 'subsubsection*',
                'paragraph', 'subparagraph'):
        return heading('. {}.')
    if name in ('chapter', 'chapter*'):
        return heading('. Chapter: {}.')
    if name == 'title':
        return heading('. Title: {}.')
    if name == 'author':
        return heading('. Author: {}.')
    if name == 'abstract':
        return _emit(out, 'label', '. Abstract.', node=node, off=off)

    if name in INLINE_TEXT_MACROS:
        return _emit(out, 'text', _get_arg_text(node, content, off),
                     node=node, off=off)

    if name == 'footnote':
        inner = _get_arg_text(node, content, off)
        return _emit(out, 'text', f', footnote: {inner},', node=node, off=off)

    if name == 'item':
        opt = ''
        if node.nodeargd and node.nodeargd.argnlist:
            opt = _get_arg_text(node, content, off)
        return _emit(out, 'label' if opt else 'sep',
                     f'. {opt}' if opt else '.', node=node, off=off)

    if name in ('\\', 'newline', 'linebreak'):
        return

    # Unknown macro: fall back to speaking its argument, if it has one.
    if node.nodeargd and node.nodeargd.argnlist:
        _emit(out, 'text', _get_arg_text(node, content, off), node=node, off=off)


def _environment(node, out, content, off):
    env = node.environmentname

    if env in SKIP_ENVS:
        return

    if env in MATH_ENVS:
        inner = verbalize_nodes(node.nodelist, 'math').strip()
        if inner:
            _emit(out, 'display_math', f'. {inner}.', node=node, off=off,
                  latex=_source_of(node, content, off))
        return

    if env == 'abstract':
        _emit(out, 'label', '. Abstract.', node=node, off=off)
    elif env in THEOREM_ENVS:
        _emit(out, 'label', f'. {env.capitalize()}.', node=node, off=off)

    # document, itemize, enumerate, description and anything unrecognised:
    # just walk the children so nested math becomes its own segment.
    _walk(node.nodelist, out, content, off)


def _get_arg_text(node, content, off, _n=0):
    """Spoken text for the n-th required (curly-brace) argument of a macro."""
    if node.nodeargd is None:
        return ''
    count = 0
    for arg in (node.nodeargd.argnlist or []):
        if arg is None:
            continue
        if isinstance(arg, LatexGroupNode):
            if count == _n:
                return _text_of(arg.nodelist, content, off)
            count += 1
        elif isinstance(arg, LatexCharsNode) and count == _n:
            return arg.chars
    return ''


def _join_segments(segments):
    text = ' '.join(s for s in segments if s and s.strip())
    # Clean up spacing around punctuation
    text = re.sub(r'\s+([.,;:])', r'\1', text)
    text = re.sub(r'\s{2,}', ' ', text)
    text = re.sub(r'\.\s*\.', '.', text)
    return text.strip()


def _fallback_strip(content):
    """Last-resort: strip all LaTeX commands and return raw text."""
    text = re.sub(r'\\[a-zA-Z]+\*?\s*(\{[^}]*\})*', ' ', content)
    text = re.sub(r'[${}]', ' ', text)
    text = re.sub(r'\s+', ' ', text)
    return text.strip()
