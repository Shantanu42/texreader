"""TTS backends for texreader."""

import subprocess
import sys
import tempfile
import os


def speak(text, backend='say', voice=None, rate=None):
    if backend == 'say':
        _speak_say(text, voice=voice, rate=rate)
    elif backend == 'pyttsx3':
        _speak_pyttsx3(text, voice=voice, rate=rate)
    elif backend == 'openai':
        _speak_openai(text, voice=voice)
    else:
        raise ValueError(f'Unknown TTS backend: {backend}')


def _speak_say(text, voice=None, rate=None):
    cmd = ['say']
    if voice:
        cmd += ['-v', voice]
    if rate:
        cmd += ['-r', str(rate)]
    # Write to temp file to avoid shell quoting issues with long text
    with tempfile.NamedTemporaryFile(mode='w', suffix='.txt',
                                     delete=False, encoding='utf-8') as f:
        f.write(text)
        tmp = f.name
    try:
        cmd += ['-f', tmp]
        subprocess.run(cmd, check=True)
    finally:
        os.unlink(tmp)


def _speak_pyttsx3(text, voice=None, rate=None):
    try:
        import pyttsx3
    except ImportError:
        print('pyttsx3 not installed. Run: pip install pyttsx3', file=sys.stderr)
        sys.exit(1)
    engine = pyttsx3.init()
    if rate:
        engine.setProperty('rate', int(rate))
    if voice:
        for v in engine.getProperty('voices'):
            if voice.lower() in v.name.lower():
                engine.setProperty('voice', v.id)
                break
    engine.say(text)
    engine.runAndWait()


def _speak_openai(text, voice=None):
    try:
        import openai
    except ImportError:
        print('openai not installed. Run: pip install openai', file=sys.stderr)
        sys.exit(1)
    voice = voice or 'nova'
    client = openai.OpenAI()
    with tempfile.NamedTemporaryFile(suffix='.mp3', delete=False) as f:
        tmp = f.name
    try:
        response = client.audio.speech.create(
            model='tts-1-hd',
            voice=voice,
            input=text,
        )
        response.stream_to_file(tmp)
        subprocess.run(['afplay', tmp], check=True)
    finally:
        os.unlink(tmp)
