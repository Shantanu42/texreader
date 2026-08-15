# texreader

Turn LaTeX into natural spoken English — and hear it read aloud.

Mathematical notation is written to be *seen*, which makes it miserable to
listen to. Screen readers say `\int_0^1 x^2\,dx` as "backslash int underscore
zero caret one". texreader says:

> integral from 0 to 1, of x squared dx

There are two ways in: a web app you can paste into, and a command-line tool.

## Web app

```bash
pip install -r requirements.txt
uvicorn web.app:app --reload
```

Open <http://localhost:8000>, paste some LaTeX (or drop in a `.tex` file), and
press **Read it**. The sentence being spoken is highlighted as it plays, and
clicking any line jumps straight to it.

Speech is synthesized **in your browser** via the Web Speech API. The server
only ever turns LaTeX into text: it needs no audio device, no API key, and
keeps no state, which is also what makes it trivial to containerize later.

Voice quality is whatever your OS provides. On macOS, the *Samantha* and
*Daniel* voices are noticeably better than the default; Chrome also ships its
own higher-quality "Google" voices.

## Command line

```bash
python -m texreader paper.tex                  # read it aloud (macOS `say`)
python -m texreader paper.tex --no-audio       # print the spoken text instead
python -m texreader paper.tex --out spoken.txt # write it to a file
python -m texreader paper.tex --voice Samantha --rate 180
python -m texreader paper.tex --tts openai     # needs OPENAI_API_KEY
```

The CLI's `say` and `afplay` backends are macOS-only. The web app has no such
constraint.

## Using it as a library

```python
from texreader import parse_tex_string, parse_tex_segments, verbalize_math_str

verbalize_math_str(r'\frac{1}{3}')                 # '1 over 3'
parse_tex_string(r'Let $x^2 > 0$.')                # 'Let x squared greater than 0.'
parse_tex_segments(source)                         # one dict per sentence
```

`parse_tex_segments` is what the web app uses. Each segment is one sentence,
one display equation, or one heading:

```python
{
  'id': 3,                       # stable index
  'kind': 'text',                # heading | text | display_math | label | sep
  'text': 'Let f: the reals ...',# what gets spoken
  'latex': '$f:\\mathbb{R}$',    # the source it came from
  'pos': 42, 'len': 31,          # offsets into the original string
  'has_math': True,
}
```

Inline math stays *inside* its sentence rather than becoming its own segment.
That matters: each segment is spoken as a separate utterance, and the pause
between utterances would otherwise chop every sentence containing a symbol
into stilted fragments.

Segments with `kind == 'sep'` carry only punctuation. They shape the joined
text but should not be rendered or spoken on their own.

## API

| Endpoint | Body | Returns |
|---|---|---|
| `POST /api/verbalize` | `{"source": "..."}` | `{"segments": [...], "text": "..."}` |
| `POST /api/verbalize-math` | `{"latex": "x^2"}` | `{"text": "x squared"}` |
| `GET /api/health` | — | `{"status": "ok"}` |

Input is capped at 1 MB. Malformed LaTeX degrades to a best-effort text strip
rather than erroring, so a half-typed formula still reads.

## What it understands

Fractions (`a over b`, or "the fraction …, over …" when the operands are
complex), superscripts as English (`squared`, `cubed`, `inverse`, `transpose`,
`Hermitian`), big operators with their limits (`integral from a to b, of`),
limits (`limit as h approaches 0, of`), roots, matrices (`the matrix with
rows: a, b; c, d`), `cases` (`1 if x greater than 0; or …`), Greek, blackboard
and script letters, accents, and the usual relation and operator symbols.

At the document level it handles sections, theorem-like environments,
`itemize`/`enumerate`, and `abstract`, and skips the things you do not want
read aloud: `figure`, `verbatim`, `tikzpicture`, `\cite`, `\label`, `\ref`.

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

`tests/fixtures/golden.txt` pins the spoken output for the sample document, so
changes to the heuristics have to be deliberate. `golden-prerefactor.txt` is
the output from before the web app existed, kept for reference; the two differ
only in that stray double periods before section headings are now collapsed.

## Layout

```
texreader/          the library — parsing and verbalizing, pure Python
  tex_parser.py       document → segments
  verbalizer.py       math → spoken English (the interesting part)
  tts.py              CLI-only speech backends (macOS `say`, pyttsx3, OpenAI)
  cli.py              command-line entry point
web/                the web app
  app.py              FastAPI: three endpoints, no state
  static/             vanilla JS, no build step
tests/
```
