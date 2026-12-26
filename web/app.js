(function () {
  'use strict';

  const el = id => document.getElementById(id);
  const guessInput = el('guess');
  const marksInput = el('marks');
  const inspectInput = el('inspect-word');
  const poolSelect = el('pool');
  const presetSelect = el('preset');
  const modeSelect = el('mode');
  const percent = new Intl.NumberFormat('en', { style: 'percent', maximumFractionDigits: 4 });
  const number = new Intl.NumberFormat('en', { maximumFractionDigits: 4 });
  const scoreNumber = new Intl.NumberFormat('en', { maximumFractionDigits: 6 });
  const termNames = {
    H: 'H · Clean entropy', map_bucket: 'MAP bucket mass', largest: 'Largest bucket mass',
    I: 'I · Mutual information', J: 'J · Jensen–Shannon divergence',
    R: 'R · Submit readiness', E: 'E · Expected MAP confidence',
  };
  const markNames = ['absent', 'misplaced', 'correct position'];

  let dispatch;
  let sphereSizes;
  let problem;
  let view;
  let inspected;
  let lastInspection;
  let busy = false;

  function request(operation, payload = {}) {
    const response = JSON.parse(dispatch(operation, JSON.stringify(payload)));
    if (response.error) throw new Error(response.error);
    return response.value;
  }

  function formatPercent(value) {
    return value > 0 && value < 0.000001
      ? (100 * value).toExponential(2) + '%'
      : percent.format(value);
  }

  function formatScore(value) {
    if (value === 0) return '0';
    return Math.abs(value) < 0.000001 ? value.toExponential(2) : scoreNumber.format(value);
  }

  function node(tag, value) {
    const element = document.createElement(tag);
    if (value !== undefined) element.textContent = value;
    return element;
  }

  function row(...values) {
    const tr = node('tr');
    for (const value of values) {
      const td = node('td');
      td.append(value instanceof Node ? value : String(value));
      tr.append(td);
    }
    return tr;
  }

  function bar(value, label) {
    const progress = node('progress');
    progress.max = 1;
    progress.value = value;
    progress.setAttribute('aria-label', label + ': ' + formatPercent(value));
    return progress;
  }

  function setBusy(value) {
    busy = value;
    for (const id of ['pool', 'preset', 'mode', 'restart', 'make-guess', 'submit-word', 'use-suggestion', 'back']) {
      el(id).disabled = value;
    }
    if (!value && view) el('back').disabled = view.history.length === 0 && !view.submission;
    guessInput.readOnly = value;
    marksInput.readOnly = value;
    el('keyboard').inert = value;
  }

  async function runMove(message, action) {
    if (busy) return;
    document.dispatchEvent(new Event('wordle:hide-hints'));
    setBusy(true);
    el('status').textContent = message;
    // Let the browser paint the status before evaluating the Python policy.
    await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    try {
      action();
      el('status').textContent = '';
    } catch (error) {
      el('status').textContent = error.message;
    } finally {
      setBusy(false);
    }
  }

  function startProblem() {
    return runMove('Preparing the word pool…', () => {
      const result = request('start', { preset: presetSelect.value, mode: modeSelect.value, pool: poolSelect.value });
      problem = result.problem;
      view = result.view;
      inspected = null;
      lastInspection = null;
      el('noise-trace').open = false;
      el('noise-trace').hidden = modeSelect.value !== 'simulate';
      el('scoring').open = false;
      el('buckets').open = false;
      el('inspection').open = false;
      guessInput.value = marksInput.value = '';
      el('inspection-status').textContent = '';

      const { p, q, K } = problem.noise;
      el('noise-info').dataset.tip = number.format(problem.word_count) + ' candidates. One-letter noise: ' +
        formatPercent(p) + '; two-letter noise: ' + formatPercent(q) + '. At least one of the first ' + K +
        ' turns is noisy.' + (poolSelect.value === 'adversarial' ? ' The original Team 13 candidate list.' : '');
      render();
    });
  }

  function changeHistory(operation, payload) {
    return runMove('Updating the solver…', () => {
      view = request(operation, payload);
      guessInput.value = marksInput.value = '';
      render();
    });
  }

  function tiles(word, marks) {
    return Array.from({ length: 5 }, (_, i) => {
      const tile = node('span', (word[i] ?? '').toUpperCase());
      tile.className = 'tile';
      if (marks) {
        tile.dataset.mark = marks[i];
        tile.dataset.tip = markNames[marks[i]];
      }
      return tile;
    });
  }

  function renderDraft() {
    el('draft-tiles').replaceChildren(...tiles(guessInput.value));
  }

  function renderBoard() {
    const { history, submission } = view;
    const historyElement = el('history');
    historyElement.replaceChildren(...history.map(({ guess, marks }, i) => {
      const line = node('div');
      line.className = 'tiles';
      line.setAttribute('role', 'group');
      line.setAttribute('aria-label', 'Guess ' + (i + 1) + ': ' + guess + ', ' +
        [...marks].map(mark => markNames[mark]).join(', '));
      for (const tile of tiles(guess, marks)) {
        tile.setAttribute('aria-hidden', 'true');
        line.append(tile);
      }
      return line;
    }));
    historyElement.scrollTop = historyElement.scrollHeight;
    renderDraft();
    el('empty-rows').replaceChildren(...Array.from({ length: Math.max(0, 5 - history.length) }, () => {
      const placeholder = node('div');
      placeholder.className = 'tiles';
      placeholder.append(...tiles(''));
      return placeholder;
    }));

    el('observe').hidden = Boolean(submission);
    el('marks-field').hidden = modeSelect.value !== 'manual';
    marksInput.required = modeSelect.value === 'manual';
    marksInput.disabled = modeSelect.value !== 'manual';
    el('step').textContent = history.length + (history.length === 1 ? ' guess' : ' guesses');
    el('back').disabled = !history.length && !submission;

    el('result').hidden = !submission;
    if (submission) {
      el('result').textContent = submission.correct === null ? 'Submitted ' + submission.word + '.' :
        submission.correct ? 'Solved: ' + submission.word + '.' :
          'Incorrect: ' + submission.word + '.';
    }
  }

  function renderNoiseTrace() {
    const panel = el('noise-trace');
    if (!panel.open || panel.hidden) {
      el('true-secret').textContent = '';
      el('trace-rows').replaceChildren();
      el('trace-table').hidden = true;
      return;
    }

    const trace = request('noise_trace');
    el('true-secret').textContent = trace.secret.toUpperCase();
    el('trace-empty').hidden = trace.turns.length > 0;
    el('trace-table').hidden = trace.turns.length === 0;
    el('trace-rows').replaceChildren(...trace.turns.map(({ turn, effective, radius, forced, changes }) => {
      const effectiveWord = node('code');
      effectiveWord.className = 'noise-word';
      const changed = new Set(changes.map(change => change.position));
      [...effective].forEach((letter, i) => {
        const cell = node('span', letter.toUpperCase());
        if (changed.has(i + 1)) cell.className = 'changed';
        effectiveWord.append(cell);
      });
      const difference = changes.map(({ position, before, after }) =>
        position + ': ' + before.toUpperCase() + ' → ' + after.toUpperCase()
      ).join(', ');
      const label = node('span', 'r=' + radius + (forced ? ' · forced' : ''));
      if (difference) {
        label.dataset.tip = difference;
        label.className = 'annotated';
        label.tabIndex = 0;
      }
      return row(turn, effectiveWord, label);
    }));
  }

  function renderDecision() {
    const { decision } = view;
    el('decision-section').hidden = !decision;
    if (!decision) return;

    el('suggestion-action').textContent = decision.action === 'submit' ? 'Submit' : 'Guess';
    el('suggestion').textContent = decision.word.toUpperCase();
    el('use-suggestion').setAttribute('aria-label', 'Fill ' + decision.word);
    el('decision-confidence').textContent = 'Cutoff ' + formatPercent(decision.cutoff);
    el('decision-confidence').dataset.tip = decision.leader.toUpperCase() + ' has ' +
      formatPercent(decision.confidence) + ' posterior probability. The solver suggests submitting once the leading word reaches the cutoff.';
    el('decision-branch').textContent = decision.branch;
    el('decision-branch').dataset.tip = decision.reason;
    el('scoring').hidden = decision.scores.length === 0;
    el('buckets').hidden = !decision.buckets?.length;
    if (decision.scores.length === 0) return;

    el('scoring-summary').dataset.tip = decision.formula + '. ' + number.format(decision.scored_count) +
      ' guesses scored using ' + number.format(decision.support_size) + ' candidates.' +
      (decision.prefix_approximation ? ' Ranking uses the base noise rates; posterior updates use the forced window.' : '');
    el('guess-scores').replaceChildren(...decision.scores.map(({ word, score }) => {
      const guessButton = node('button', word);
      guessButton.type = 'button';
      guessButton.className = 'metric';
      guessButton.setAttribute('aria-controls', 'score-factors');
      guessButton.setAttribute('aria-label', 'Score factors for ' + word);
      const entry = row(guessButton, formatScore(score));
      entry.dataset.scoreWord = word;
      return entry;
    }));
    renderFactors(decision.scores[0]);
    el('bucket-rows').replaceChildren(...(decision.buckets ?? []).map(({ marks, mass, count }) =>
      row(marks, formatPercent(mass), bar(mass, marks), count)));
  }

  function renderFactors(entry) {
    el('factor-caption').textContent = entry.word.toUpperCase() + ' score factors';
    el('factor-rows').replaceChildren(...entry.factors.map(factor =>
      row(termNames[factor.name], formatScore(factor.value), formatScore(factor.weight), formatScore(factor.contribution))));
    el('factor-total').textContent = formatScore(entry.score);
    for (const scored of el('guess-scores').querySelectorAll('[data-score-word]')) {
      scored.querySelector('button').setAttribute('aria-pressed', String(scored.dataset.scoreWord === entry.word));
    }
  }

  function selectedCandidate() {
    return inspected ?? view.leader;
  }

  function renderPosterior() {
    const { confidence, leader, active_count: active, posterior, contender_odds: odds, other_mass: other } = view;
    const selected = selectedCandidate();
    el('leader').textContent = number.format(active) + ' active';
    el('leader').dataset.tip = 'MAP: ' + leader.toUpperCase() + ' (' + formatPercent(confidence) + '). ' +
      number.format(active) + ' of ' + number.format(problem.word_count) +
      ' candidates are still possible. The table shows up to six within ' + odds + ':1 of the leader.';
    el('posterior-caption').textContent = 'Leaders within ' + odds + ':1 of the MAP word';
    const remaining = active - posterior.length;
    el('posterior-rest').hidden = remaining === 0;
    el('posterior-rest').textContent = 'Others (' + number.format(remaining) + ') · ' + formatPercent(other);
    const K = problem.noise.K;
    el('phase').hidden = view.history.length >= K;
    el('phase').textContent = 'Forced ' + view.history.length + '/' + K;
    el('phase').dataset.tip = 'The first ' + K + ' observations share a noise schedule with at least one noisy turn.';

    el('posterior').replaceChildren(...posterior.map(({ word, before, after }) => {
      const button = node('button', word);
      button.type = 'button';
      button.dataset.candidate = word;
      button.dataset.tip = 'Before: ' + formatPercent(before) + '. Now: ' + formatPercent(after) +
        '. Select for likelihood by radius.';
      button.setAttribute('aria-pressed', String(word === selected));
      return row(button, bar(after, word), formatPercent(after));
    }));
  }

  function renderLikelihood(candidate = selectedCandidate(), info) {
    if (!el('inspection').open) return;
    if (!info && lastInspection?.view === view && lastInspection.candidate === candidate) return;
    info ??= request('inspect', { candidate });
    lastInspection = { view, candidate };
    const result = info.likelihood;
    inspectInput.value = candidate;
    el('inspection-status').textContent = '';
    el('likelihood-table').hidden = !result;

    const posterior = candidate + ' · Posterior: ' + formatPercent(info.before) + ' → ' + formatPercent(info.after);
    if (!result) {
      el('likelihood-note').textContent = posterior;
      el('likelihood-weight').textContent = '';
      el('likelihood').replaceChildren();
      return;
    }

    el('likelihood-note').textContent = posterior + ' · Guess: ' + result.guess + ' · Feedback: ' + result.marks;
    el('likelihood').replaceChildren(...result.counts.map((count, r) =>
      row(r, count + ' / ' + number.format(sphereSizes[r]), formatPercent(result.by_radius[r]))));
    el('likelihood-weight').textContent = (result.in_prefix ? 'Prefix likelihood: ' : 'Likelihood: ') +
      formatPercent(result.weight);
  }

  function inspectWord(candidate) {
    if (busy) return;
    try {
      const info = request('inspect', { candidate });
      inspected = candidate;
      el('inspection').open = true;
      for (const button of el('posterior').querySelectorAll('button[data-candidate]')) {
        button.setAttribute('aria-pressed', String(button.dataset.candidate === candidate));
      }
      renderLikelihood(candidate, info);
    } catch (error) {
      el('inspection-status').textContent = error.message;
    }
  }

  function render() {
    renderBoard();
    renderNoiseTrace();
    renderKeyboard();
    renderDecision();
    renderPosterior();
    renderLikelihood();
  }

  function renderKeyboard() {
    for (const key of el('keyboard').querySelectorAll('[data-letter]')) {
      const letter = key.dataset.letter;
      const mass = view.letter_marginals[letter];
      const shade = Math.round(246 - 207 * Math.max(0, Math.min(1, mass)));
      const label = letter.toUpperCase() + ': ' + formatPercent(mass) + ' chance of appearing in the answer';
      key.style.setProperty('--key-bg', 'rgb(' + shade + ' ' + shade + ' ' + shade + ')');
      key.style.setProperty('--key-fg', shade < 120 ? '#fff' : '#111');
      key.setAttribute('aria-label', label);
    }
  }

  function editGuess(key) {
    if (busy || !view || view.submission) return;
    const old = guessInput.value;
    guessInput.value = key === 'Backspace' ? old.slice(0, -1) : (old + key).slice(0, 5);
    renderDraft();
  }

  function setupKeyboard() {
    for (const keys of ['qwertyuiop', 'asdfghjkl', 'zxcvbnm']) {
      const line = node('div');
      line.className = 'key-row';
      for (const key of keys) {
        const button = node('button', key.toUpperCase());
        button.type = 'button';
        button.dataset.key = key;
        button.dataset.letter = key;
        line.append(button);
      }
      if (keys === 'zxcvbnm') {
        const button = node('button', '⌫');
        button.type = 'button';
        button.dataset.key = 'Backspace';
        button.setAttribute('aria-label', 'Delete letter');
        line.append(button);
      }
      el('keyboard').append(line);
    }
    el('keyboard').addEventListener('click', event => {
      const button = event.target.closest('button[data-key]');
      if (button) editGuess(button.dataset.key);
    });
    el('draft').addEventListener('click', () => {
      if (!busy) guessInput.focus();
    });
    guessInput.addEventListener('input', () => {
      guessInput.value = guessInput.value.toLowerCase().replace(/[^a-z]/g, '').slice(0, 5);
      renderDraft();
    });
    document.addEventListener('keydown', event => {
      if (busy || !view || view.submission || event.ctrlKey || event.metaKey || event.altKey ||
          event.target.closest('input, select, a, textarea, summary')) return;
      if (/^[a-z]$/i.test(event.key) || event.key === 'Backspace') {
        event.preventDefault();
        editGuess(event.key === 'Backspace' ? event.key : event.key.toLowerCase());
      } else if (event.key === 'Enter' && !event.target.closest('button') && guessInput.value.length === 5) {
        event.preventDefault();
        el('observe').requestSubmit();
      }
    });
  }

  async function start() {
    try {
      const runtime = await globalThis.loadPyodide();
      runtime.globals.set('_wordle_sources', JSON.stringify(globalThis.WordleSources));
      runtime.runPython(
        'import json, sys\n' +
        'from pathlib import Path\n' +
        'for name, source in json.loads(_wordle_sources).items():\n' +
        '    path = Path(name)\n' +
        '    path.parent.mkdir(parents=True, exist_ok=True)\n' +
        '    path.write_text(source, encoding="utf-8")\n' +
        'sys.path.insert(0, str(Path.cwd()))\n' +
        'from core.engine import SPHERE_SIZES\n' +
        'from web.bridge import dispatch\n' +
        'del _wordle_sources\n'
      );
      dispatch = runtime.globals.get('dispatch');
      sphereSizes = JSON.parse(runtime.runPython('json.dumps(SPHERE_SIZES)'));
      presetSelect.replaceChildren(...request('presets').map(item => new Option(item.title, item.id)));
      setupKeyboard();
      await startProblem();
      el('loading').hidden = true;
      el('interactive').hidden = false;
    } catch (error) {
      el('loading').textContent = 'Could not load the browser Python runtime: ' + error.message;
      return;
    }

    presetSelect.addEventListener('change', startProblem);
    poolSelect.addEventListener('change', startProblem);
    modeSelect.addEventListener('change', startProblem);
    el('restart').addEventListener('click', startProblem);
    el('back').addEventListener('click', () => changeHistory('back'));
    el('noise-trace').addEventListener('toggle', () => {
      if (view) renderNoiseTrace();
    });
    el('inspection').addEventListener('toggle', () => {
      if (view && el('inspection').open) renderLikelihood();
    });
    el('use-suggestion').addEventListener('click', () => {
      if (!view.decision || busy) return;
      guessInput.value = view.decision.word;
      renderDraft();
      if (view.decision.action === 'submit') el('submit-word').focus();
      else if (modeSelect.value === 'manual') marksInput.focus();
      else el('make-guess').focus();
    });
    el('observe').addEventListener('submit', event => {
      event.preventDefault();
      changeHistory('observe', { guess: guessInput.value.toLowerCase(), marks: marksInput.value.trim() });
    });
    el('submit-word').addEventListener('click', () => {
      if (guessInput.reportValidity()) changeHistory('submit', { word: guessInput.value.toLowerCase() });
    });
    el('posterior').addEventListener('click', event => {
      const button = event.target.closest('button[data-candidate]');
      if (button) inspectWord(button.dataset.candidate);
    });
    el('guess-scores').addEventListener('click', event => {
      const selected = event.target.closest('[data-score-word]');
      const entry = selected && view.decision?.scores.find(item => item.word === selected.dataset.scoreWord);
      if (entry) renderFactors(entry);
    });
    inspectInput.addEventListener('input', () => {
      if (busy) return;
      const matches = request('find_words', { prefix: inspectInput.value });
      el('inspect-suggestions').replaceChildren(...matches.map(word => new Option(word, word)));
    });
    el('inspect-form').addEventListener('submit', event => {
      event.preventDefault();
      inspectWord(inspectInput.value.trim().toLowerCase());
    });
  }

  start();
})();
