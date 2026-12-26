# Noisy Wordle

Open [index.html](PROJECT/wordle/archived/index.html) in a browser. The page downloads [Pyodide](https://pyodide.org/en/stable/usage/quickstart.html) to run the Python solver. It needs an internet connection on startup. Publish this directory as the site root to serve it without a Python server.

- [Algorithm specification](specification.html) and [Markdown source](specifiation.md)
- [Python solver](engine.py) — feedback likelihood, posterior inference, and simulation
- [Word pool](words.txt), [Team 13 adversarial puzzle](adversarial.json), [noise tracks](problems.json), and [guess and submit policy](PROJECT/wordle/archived/core/policy.py)
- [Python session bridge](bridge.py) and [browser controls](app.js)

Choose a puzzle and noise track, then use **Type a guess** or the on-screen keyboard. The letters appear in the grid. Enter makes a guess; **Submit** commits to the typed word. Feedback is green for an exact match, yellow for a misplaced letter, and gray for an absent letter. Full-pool puzzles draw hidden answers from a shuffled pool without repeats until the pool is exhausted or the page is reloaded. The adversarial puzzle uses the original candidate list and fixed answer. Manual sessions accept feedback you enter.

Each word in the selected pool is a legal guess and starts with prior mass. The browser shows up to six candidates within 4:1 odds of the MAP word and reports the remaining posterior mass. Open **Feedback likelihood** to look up any pool word, including an eliminated candidate. In **Scores & factors**, select a guess to see its factor values, weights, and contributions.

The game and solver are side by side on wide screens and stacked on narrow ones. Keyboard shading shows the posterior probability that a letter occurs at least once in the answer, independently of the feedback colors on guessed tiles.

In simulated mode, **Reveal noise** shows the true secret and the effective secret for each observed turn, with changed letters marked. It starts closed for each puzzle.

The solver groups equivalent candidates once per guess and active set. Groups share radius counts and mixed likelihoods, including across guesses with the same letter-equality pattern. The forced-prefix update reuses prior observations' likelihood rows. After the prefix, it counts only active groups and only radii with nonzero mixture weight. The inspector computes all three radii when requested.

Use the same solver directly from Python:

```python
from core.engine import Model

solver = Model(["allee", "apple", "apply"], p=0, q=0, K=3)
state = solver.observe(solver.initial(), "allee", "21002")
print(dict(zip(solver.words, state.probabilities)))
```

After editing the Python sources, presets, or specification, run `python3 build_web.py`. Commit the generated `web/python-source.js` and `web/specification-source.js` with the sources. The bundles let both pages access their source files when opened directly from disk.
