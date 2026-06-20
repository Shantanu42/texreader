"""Parse a .tex file into a sequence of spoken text segments."""

import re
from pylatexenc.latexwalker import (
    LatexWalker, LatexCharsNode, LatexMacroNode, LatexGroupNode,
    LatexMathNode, LatexEnvironmentNode, LatexCommentNode,
)
from verbalizer import verbalize_nodes, verbalize_math_str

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


def parse_tex(filepath):
    """Read a .tex file and return a spoken English string."""
    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()

    # Strip preamble (everything before \begin{document})
    doc_match = re.search(r'\\begin\s*\{document\}', content)
    if doc_match:
        content = content[doc_match.end():]
    end_match = re.search(r'\\end\s*\{document\}', content)
    if end_match:
        content = content[:end_match.start()]

    lw = LatexWalker(content)
    try:
        nodes, _, _ = lw.get_latex_nodes()
    except Exception as e:
        # Fall back to raw text with math stripped if parse fails
        return _fallback_strip(content)

    segments = _walk_document(nodes)
    text = _join_segments(segments)
    return text


def _walk_document(nodes):
    segments = []
    for node in (nodes or []):
        seg = _doc_node(node)
        if seg:
            segments.append(seg)
    return segments


def _doc_node(node):
    if isinstance(node, LatexCommentNode):
        return None

    if isinstance(node, LatexCharsNode):
        t = node.chars
        # Collapse runs of whitespace/newlines into single space
        t = re.sub(r'\n{2,}', '. ', t)
        t = re.sub(r'[ \t]+', ' ', t)
        return t if t.strip() else None

    if isinstance(node, LatexGroupNode):
        segs = _walk_document(node.nodelist)
        return _join_segments(segs) or None

    if isinstance(node, LatexMathNode):
        inner = verbalize_nodes(node.nodelist, 'math').strip()
        if not inner:
            return None
        if node.displaytype == 'display':
            return f'. {inner}.'
        return inner

    if isinstance(node, LatexMacroNode):
        return _doc_macro(node)

    if isinstance(node, LatexEnvironmentNode):
        return _doc_environment(node)

    return None


def _doc_macro(node):
    name = node.macroname

    if name in SKIP_MACROS:
        return None

    # Section headings
    if name in ('section', 'section*'):
        inner = _get_arg_text(node, 0)
        return f'. Section: {inner}.'
    if name in ('subsection', 'subsection*'):
        inner = _get_arg_text(node, 0)
        return f'. Subsection: {inner}.'
    if name in ('subsubsection', 'subsubsection*'):
        inner = _get_arg_text(node, 0)
        return f'. {inner}.'
    if name in ('chapter', 'chapter*'):
        inner = _get_arg_text(node, 0)
        return f'. Chapter: {inner}.'
    if name in ('paragraph', 'subparagraph'):
        inner = _get_arg_text(node, 0)
        return f'. {inner}.'
    if name == 'title':
        inner = _get_arg_text(node, 0)
        return f'. Title: {inner}.'
    if name == 'author':
        inner = _get_arg_text(node, 0)
        return f'. Author: {inner}.'
    if name == 'abstract':
        return '. Abstract.'

    # Inline text formatting
    if name in INLINE_TEXT_MACROS:
        inner = _get_arg_text(node, 0)
        return inner

    # Citations / references → brief spoken note
    if name == 'cite':
        return None  # skip citation noise
    if name == 'ref':
        return None
    if name == 'footnote':
        inner = _get_arg_text(node, 0)
        return f', footnote: {inner},'

    # List items
    if name == 'item':
        opt = _get_arg_text(node, 0) if node.nodeargd and node.nodeargd.argnlist else ''
        return f'. {opt}' if opt else '. '

    # Line breaks
    if name in ('\\', 'newline', 'linebreak'):
        return ' '

    # Theorem-like labels
    if name in ('begin',):
        return None

    # Try to extract argument content
    if node.nodeargd and node.nodeargd.argnlist:
        inner = _get_arg_text(node, 0)
        if inner and inner.strip():
            return inner

    return None


def _doc_environment(node):
    env = node.environmentname

    if env in SKIP_ENVS:
        return None

    if env == 'document':
        segs = _walk_document(node.nodelist)
        return _join_segments(segs)

    if env in ('abstract',):
        segs = _walk_document(node.nodelist)
        return '. Abstract. ' + _join_segments(segs)

    if env in ('itemize', 'enumerate', 'description'):
        segs = _walk_document(node.nodelist)
        return _join_segments(segs)

    if env in ('theorem', 'lemma', 'proposition', 'corollary',
               'definition', 'remark', 'example', 'proof'):
        label = env.capitalize()
        segs = _walk_document(node.nodelist)
        return f'. {label}. {_join_segments(segs)}'

    if env in MATH_ENVS:
        inner = verbalize_nodes(node.nodelist, 'math').strip()
        return f'. {inner}.' if inner else None

    # Generic: walk children
    segs = _walk_document(node.nodelist)
    return _join_segments(segs) or None


def _get_arg_text(node, _n=0):
    """Get spoken text for the first required (curly-brace) argument of a macro."""
    if node.nodeargd is None:
        return ''
    count = 0
    for arg in (node.nodeargd.argnlist or []):
        if arg is None:
            continue
        if isinstance(arg, LatexGroupNode):
            if count == _n:
                segs = _walk_document(arg.nodelist)
                return _join_segments(segs)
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
