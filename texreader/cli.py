#!/usr/bin/env python3
"""texreader — read a LaTeX file aloud, verbalizing math naturally."""

import argparse
import sys
from .tex_parser import parse_tex
from .tts import speak


def main():
    p = argparse.ArgumentParser(
        description='Read a .tex file aloud, converting math to spoken English.')
    p.add_argument('input', help='Input .tex file')
    p.add_argument('--out', metavar='FILE',
                   help='Write spoken text to FILE instead of (or in addition to) speaking')
    p.add_argument('--no-audio', action='store_true',
                   help='Produce text only, do not play audio')
    p.add_argument('--tts', default='say', choices=['say', 'pyttsx3', 'openai'],
                   help='TTS backend (default: say)')
    p.add_argument('--voice', default=None,
                   help='Voice name for TTS (e.g. "Samantha" for macOS say)')
    p.add_argument('--rate', type=int, default=None,
                   help='Speech rate in words per minute')
    args = p.parse_args()

    print(f'Parsing {args.input}...', file=sys.stderr)
    text = parse_tex(args.input)

    if args.out:
        with open(args.out, 'w', encoding='utf-8') as f:
            f.write(text)
        print(f'Written to {args.out}', file=sys.stderr)

    if not args.no_audio:
        print('Speaking...', file=sys.stderr)
        speak(text, backend=args.tts, voice=args.voice, rate=args.rate)
    elif not args.out:
        print(text)


if __name__ == '__main__':
    main()
