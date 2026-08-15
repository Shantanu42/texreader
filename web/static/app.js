'use strict';

const synth = window.speechSynthesis;

const el = {
  source: document.getElementById('source'),
  dropZone: document.getElementById('drop-zone'),
  fileInput: document.getElementById('file-input'),
  readBtn: document.getElementById('read-btn'),
  sampleBtn: document.getElementById('sample-btn'),
  clearBtn: document.getElementById('clear-btn'),
  status: document.getElementById('status'),
  controls: document.getElementById('controls'),
  playBtn: document.getElementById('play-btn'),
  pauseBtn: document.getElementById('pause-btn'),
  stopBtn: document.getElementById('stop-btn'),
  voiceSelect: document.getElementById('voice-select'),
  rate: document.getElementById('rate'),
  rateOut: document.getElementById('rate-out'),
  segments: document.getElementById('segments'),
  segCount: document.getElementById('seg-count'),
};

/** Segments we can actually speak (server 'sep' segments are punctuation only). */
let speakable = [];
/** Index of the segment currently being spoken. */
let cursor = 0;
/**
 * Bumped on every transport change. Utterance callbacks capture the value
 * current when they were created and bail if it has moved on, which is what
 * stops a cancelled utterance's `onend` from advancing the chain.
 */
let generation = 0;
let state = 'idle'; // 'idle' | 'playing' | 'paused'
let voices = [];

const SAMPLE = String.raw`\section{Introduction}

Let $f:\mathbb{R} \to \mathbb{R}$ be a continuous function.
We say $f$ is differentiable at $x_0$ if the limit
\[
  f'(x_0) = \lim_{h \to 0} \frac{f(x_0 + h) - f(x_0)}{h}
\]
exists and is finite.

\section{Basic Calculus}

The fundamental theorem of calculus states that if $F'(x) = f(x)$, then
\begin{equation}
  \int_a^b f(x)\, dx = F(b) - F(a).
\end{equation}

For example, $\int_0^1 x^2\, dx = \frac{1}{3}$.

\subsection{Taylor Series}

A function $f$ can be expanded as
\[
  f(x) = \sum_{n=0}^{\infty} \frac{f^{(n)}(a)}{n!} (x - a)^n.
\]

The norm of a vector is $\|x\| = \sqrt{x_1^2 + x_2^2 + \cdots + x_n^2}$.
`;

// ---------------------------------------------------------------- fetching

/** Parse and render, without speaking. Resolves true if there is anything to say. */
async function parseSource() {
  const source = el.source.value.trim();
  if (!source) {
    setStatus('Paste some LaTeX first, or drop in a .tex file.', true);
    el.source.focus();
    return false;
  }

  stop();
  el.readBtn.disabled = true;
  setStatus('Parsing…');

  try {
    const res = await fetch('/api/verbalize', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ source }),
    });

    if (!res.ok) {
      const body = await res.json().catch(() => ({}));
      throw new Error(body.detail || `Server returned ${res.status}`);
    }

    const data = await res.json();
    render(data.segments || []);
    return speakable.length > 0;
  } catch (err) {
    setStatus(err.message || 'Something went wrong.', true);
    return false;
  } finally {
    el.readBtn.disabled = false;
  }
}

/** Parse and immediately start speaking -- what the "Read it" button promises. */
async function readIt() {
  if (!(await parseSource())) return;
  if (!synth) return;
  setStatus('Reading…');
  speakFrom(0);
}

// --------------------------------------------------------------- rendering

/** Segment text is tuned for speech; trim the joining punctuation for display. */
function displayText(text) {
  return text.replace(/^[\s.]+/, '').replace(/\s+([.,;:])/g, '$1').trim();
}

function render(segments) {
  speakable = segments.filter((s) => s.kind !== 'sep' && s.text.trim());
  cursor = 0;
  el.segments.replaceChildren();

  if (!speakable.length) {
    el.segments.innerHTML =
      '<p class="empty">Nothing readable came out of that. Is the document empty, or all inside a figure or verbatim block?</p>';
    el.controls.hidden = true;
    el.segCount.textContent = '';
    setStatus('');
    return;
  }

  speakable.forEach((seg, i) => {
    const node = document.createElement('div');
    node.className = `seg seg-${seg.kind}`;
    node.dataset.index = String(i);
    node.setAttribute('role', 'button');
    node.tabIndex = 0;
    node.title = 'Click to read from here';

    const line = document.createElement('span');
    line.textContent = displayText(seg.text);
    node.appendChild(line);

    // Showing the original LaTeX is only useful where it is the actual maths.
    if (seg.latex && (seg.kind === 'display_math' || seg.has_math)) {
      const tex = document.createElement('code');
      tex.className = 'tex';
      tex.textContent = seg.latex.trim();
      node.appendChild(tex);
    }

    node.addEventListener('click', () => speakFrom(i));
    node.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault();
        speakFrom(i);
      }
    });

    el.segments.appendChild(node);
  });

  const n = speakable.length;
  el.segCount.textContent = `${n} segment${n === 1 ? '' : 's'}`;
  el.controls.hidden = false;
  setStatus(synth ? 'Ready. Press Play, or click any line to start there.' : '');
}

function segNodes() {
  return el.segments.querySelectorAll('.seg');
}

function highlight(i) {
  segNodes().forEach((node, j) => {
    node.classList.toggle('speaking', j === i);
    node.classList.toggle('spoken', j < i);
  });
  const active = el.segments.querySelector('.seg.speaking');
  if (active) active.scrollIntoView({ block: 'nearest' });
}

function clearHighlight() {
  segNodes().forEach((n) => n.classList.remove('speaking', 'spoken'));
}

// --------------------------------------------------------------- playback

let primed = false;

/**
 * Safari only allows the first speak() to originate from a user gesture, and
 * "Read it" reaches speakFrom() after awaiting the parse -- by which point the
 * gesture's call stack is gone. Burning a silent utterance synchronously in the
 * click handler unlocks synthesis before that happens.
 */
function primeSpeech() {
  if (primed || !synth) return;
  primed = true;
  try {
    const u = new SpeechSynthesisUtterance('');
    u.volume = 0;
    synth.speak(u);
  } catch (_) {
    /* Priming is best-effort; browsers that don't need it may reject it. */
  }
}

function speakFrom(i) {
  if (!synth || !speakable.length) return;

  const gen = ++generation;
  synth.cancel();
  cursor = i;
  setState('playing');

  // Chrome mis-handles speak() issued in the same tick as cancel(); yielding
  // once lets the queue actually drain first.
  setTimeout(() => speakIndex(i, gen), 0);
}

function speakIndex(i, gen) {
  if (gen !== generation) return;

  if (i >= speakable.length) {
    setState('idle');
    clearHighlight();
    setStatus('Finished.');
    return;
  }

  cursor = i;
  const utter = new SpeechSynthesisUtterance(speakable[i].text);
  utter.rate = parseFloat(el.rate.value);
  const voice = voices[el.voiceSelect.value];
  if (voice) {
    utter.voice = voice;
    utter.lang = voice.lang;
  }

  // onstart, not a boundary event: boundary support is patchy across browsers,
  // whereas one utterance per segment gives exact highlighting everywhere.
  utter.onstart = () => { if (gen === generation) highlight(i); };
  utter.onend = () => { if (gen === generation) speakIndex(i + 1, gen); };
  utter.onerror = (e) => {
    if (gen !== generation) return;
    // 'interrupted'/'canceled' are what a deliberate stop looks like.
    if (e.error === 'interrupted' || e.error === 'canceled') return;
    setStatus(`Speech failed: ${e.error}`, true);
    setState('idle');
  };

  synth.speak(utter);
}

function play() {
  primeSpeech();
  if (state === 'paused') {
    synth.resume();
    setState('playing');
  } else {
    speakFrom(cursor);
  }
}

function pause() {
  if (state !== 'playing') return;
  synth.pause();
  setState('paused');
}

function stop() {
  generation++;
  if (synth) synth.cancel();
  cursor = 0;
  setState('idle');
  clearHighlight();
}

function setState(next) {
  state = next;
  el.playBtn.disabled = next === 'playing';
  el.pauseBtn.disabled = next !== 'playing';
  el.stopBtn.disabled = next === 'idle';
  el.playBtn.textContent = next === 'paused' ? '▶ Resume' : '▶ Play';
}

// Chrome silently stops synthesis after ~15s. Short per-sentence utterances
// mostly avoid it; this is the belt-and-braces nudge.
setInterval(() => {
  if (state === 'playing' && synth && synth.speaking && !synth.paused) {
    synth.resume();
  }
}, 10000);

// ----------------------------------------------------------------- voices

function loadVoices() {
  if (!synth) return;
  voices = synth.getVoices();
  if (!voices.length) return;

  const preferred = voices.findIndex((v) => v.default && /^en/i.test(v.lang));
  const firstEnglish = voices.findIndex((v) => /^en/i.test(v.lang));
  const selected = preferred >= 0 ? preferred : Math.max(firstEnglish, 0);

  el.voiceSelect.replaceChildren();
  voices.forEach((v, i) => {
    const opt = document.createElement('option');
    opt.value = String(i);
    opt.textContent = `${v.name} (${v.lang})`;
    el.voiceSelect.appendChild(opt);
  });
  el.voiceSelect.value = String(selected);
}

// getVoices() is empty on first call in Chrome; the event is the real signal.
if (synth) {
  loadVoices();
  synth.addEventListener('voiceschanged', loadVoices);
}

// -------------------------------------------------------------- file input

function loadFile(file) {
  if (!file) return;
  if (file.size > 1_000_000) {
    setStatus('That file is larger than 1 MB.', true);
    return;
  }
  const reader = new FileReader();
  reader.onload = () => {
    el.source.value = reader.result;
    // Parse but stay silent: loading a file shouldn't start talking at you.
    parseSource().then((ok) => {
      if (ok) setStatus(`Loaded ${file.name}. Press Read it to hear it.`);
    });
  };
  reader.onerror = () => setStatus(`Could not read ${file.name}.`, true);
  reader.readAsText(file);
}

['dragenter', 'dragover'].forEach((evt) =>
  el.dropZone.addEventListener(evt, (e) => {
    e.preventDefault();
    el.dropZone.classList.add('dragging');
  }));

['dragleave', 'drop'].forEach((evt) =>
  el.dropZone.addEventListener(evt, (e) => {
    e.preventDefault();
    if (evt === 'dragleave' && el.dropZone.contains(e.relatedTarget)) return;
    el.dropZone.classList.remove('dragging');
  }));

el.dropZone.addEventListener('drop', (e) => loadFile(e.dataTransfer.files[0]));
el.fileInput.addEventListener('change', (e) => {
  loadFile(e.target.files[0]);
  e.target.value = '';
});

// ----------------------------------------------------------------- wiring

function setStatus(msg, isError = false) {
  el.status.textContent = msg;
  el.status.classList.toggle('error', Boolean(isError));
}

// primeSpeech must run inside the gesture, before readIt awaits the parse.
el.readBtn.addEventListener('click', () => { primeSpeech(); readIt(); });
el.playBtn.addEventListener('click', play);
el.pauseBtn.addEventListener('click', pause);
el.stopBtn.addEventListener('click', stop);

el.sampleBtn.addEventListener('click', () => {
  el.source.value = SAMPLE;
  parseSource();
});

el.clearBtn.addEventListener('click', () => {
  stop();
  el.source.value = '';
  speakable = [];
  el.controls.hidden = true;
  el.segCount.textContent = '';
  el.segments.innerHTML = '<p class="empty">Cleared. Paste some LaTeX to start again.</p>';
  setStatus('');
  el.source.focus();
});

el.rate.addEventListener('input', () => {
  el.rateOut.textContent = `${parseFloat(el.rate.value).toFixed(1)}×`;
  // Rate only applies when an utterance starts, so restart the current one.
  if (state === 'playing') speakFrom(cursor);
});

el.voiceSelect.addEventListener('change', () => {
  if (state === 'playing') speakFrom(cursor);
});

// Ctrl/Cmd+Enter to parse from the textarea.
el.source.addEventListener('keydown', (e) => {
  if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') {
    primeSpeech();
    readIt();
  }
});

// A page unloaded mid-utterance otherwise keeps talking in some browsers.
window.addEventListener('beforeunload', () => synth && synth.cancel());

if (!synth) {
  setStatus('This browser has no speech synthesis, so text will be shown but not read.', true);
}
