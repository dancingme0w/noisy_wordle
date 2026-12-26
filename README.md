# Noisy Wordle

Noisy Wordle asks you to infer a fixed five-letter word when the feedback for each guess is computed against a possibly altered copy of the secret.

[Play in the browser](https://dancingme0w.github.io/noisy_wordle/) · [Read the specification](https://dancingme0w.github.io/noisy_wordle/specification.html)

Play with the full word pool or try Team 13's adversarial puzzle. The solver shows its posterior, breaks down each recommended guess score, and can reveal the simulated noise turn by turn.

## Solver

1. **Feedback likelihood.** A cached dynamic program counts the effective secrets that produce the observed feedback at each Hamming radius.
2. **Posterior update.** The first $K$ turns share a noise schedule that guarantees at least one perturbation. Later turns use independent likelihood updates.
3. **Guess or submit.** Rank guesses by feedback entropy or noisy lookahead. Submit the leading candidate once its posterior reaches the confidence cutoff.

## Source

[Inference](core/engine.py) · [Decision policy](core/policy.py) · [Specification source](specifiation.md)

The demo runs the Python solver in the browser via Pyodide. To run it locally, open [index.html](index.html). After editing the Python code, data, or specification, run `python3 build_web.py` to regenerate the browser bundles.
