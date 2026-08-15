"""texreader — turn LaTeX into natural spoken English."""

from .tex_parser import (
    parse_tex, parse_tex_string, parse_tex_segments, segments_to_text,
)
from .verbalizer import verbalize_math_str

__all__ = [
    'parse_tex',
    'parse_tex_string',
    'parse_tex_segments',
    'segments_to_text',
    'verbalize_math_str',
]
