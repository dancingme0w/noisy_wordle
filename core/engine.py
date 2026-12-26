"""Noisy Wordle inference without any browser or server dependencies."""

from dataclasses import dataclass
from functools import cache, cached_property
from itertools import product
from math import fsum
from random import Random
from string import ascii_lowercase

ALPHABET = ascii_lowercase
SPHERE_SIZES = (1, 125, 6250)
FEEDBACK_CODES = tuple("".join(marks) for marks in product("012", repeat=5))


def check_word(word):
    if not isinstance(word, str) or len(word) != 5 or any(c not in ALPHABET for c in word):
        raise ValueError("A word must have five lowercase letters.")


def check_marks(marks):
    if not isinstance(marks, str) or len(marks) != 5 or any(c not in "012" for c in marks):
        raise ValueError("Enter five feedback marks using 0, 1, or 2.")


def feedback(effective, guess):
    check_word(effective)
    check_word(guess)
    return _feedback(effective, guess)


def _feedback(effective, guess):
    marks = ["0"] * 5
    remaining = {}
    for i, (actual, letter) in enumerate(zip(effective, guess)):
        if letter == actual:
            marks[i] = "2"
        else:
            remaining[actual] = remaining.get(actual, 0) + 1
    for i, letter in enumerate(guess):
        if marks[i] != "2" and remaining.get(letter, 0):
            marks[i] = "1"
            remaining[letter] -= 1
    return "".join(marks)


@dataclass(frozen=True)
class _FeedbackBounds:
    needed: tuple[int, ...]
    exact: tuple[bool, ...]
    green: tuple[int, ...]
    free: tuple[int, ...]
    initial_counts: tuple[int, ...]


class FeedbackCounter:
    """Share radius counts and mixed likelihoods across equivalent word pairs."""

    def __init__(self):
        self._guesses = {}
        self._bounds = {}
        self._counts = {}
        self._radius_vectors = {}
        self._mixtures = {}
        self._distributions = {}

    def _guess_pattern(self, guess):
        if guess not in self._guesses:
            check_word(guess)
            labels = {letter: i for i, letter in enumerate(dict.fromkeys(guess), 1)}
            self._guesses[guess] = (tuple(labels[letter] for letter in guess), labels)
        return self._guesses[guess]

    def partition(self, guess, candidates, indices):
        """Group candidate indices for a fixed guess, independently of feedback."""
        pattern, labels = self._guess_pattern(guess)
        groups = {}
        for i in indices:
            signature = tuple(labels.get(letter, 0) for letter in candidates[i])
            groups.setdefault(signature, []).append(i)
        return pattern, tuple((s, tuple(indices)) for s, indices in groups.items())

    def counts(self, guess, marks, candidate):
        check_marks(marks)
        check_word(candidate)
        pattern, labels = self._guess_pattern(guess)
        signature = tuple(labels.get(letter, 0) for letter in candidate)
        return tuple(self._count(pattern, marks, signature, r) for r in range(3))

    def likelihoods(self, guess, marks, candidate):
        return tuple(
            count / size
            for count, size in zip(self.counts(guess, marks, candidate), SPHERE_SIZES)
        )

    def _radius_likelihoods(self, g, marks, s, enabled):
        key = (g, marks, s, enabled)
        if key not in self._radius_vectors:
            self._radius_vectors[key] = tuple(
                self._count(g, marks, s, r) / size if enabled[r] else 0.0
                for r, size in enumerate(SPHERE_SIZES)
            )
        return self._radius_vectors[key]

    def _mixed_likelihood(self, g, marks, s, radius_weights):
        key = (g, marks, s, radius_weights)
        if key not in self._mixtures:
            self._mixtures[key] = fsum(
                weight * self._count(g, marks, s, r) / SPHERE_SIZES[r]
                for r, weight in enumerate(radius_weights)
                if weight
            )
        return self._mixtures[key]

    def distribution(self, g, s, radius_weights):
        key = (g, s, radius_weights)
        if key not in self._distributions:
            self._distributions[key] = tuple(
                self._mixed_likelihood(g, marks, s, radius_weights) for marks in FEEDBACK_CODES
            )
        return self._distributions[key]

    def _count(self, g, marks, s, radius):
        key = (g, marks, s, radius)
        if key not in self._counts:
            bounds_key = (g, marks)
            if bounds_key not in self._bounds:
                self._bounds[bounds_key] = self._feedback_bounds(g, marks)
            bounds = self._bounds[bounds_key]
            self._counts[key] = 0 if bounds is None else self._count_radius(g, s, radius, bounds)
        return self._counts[key]

    @staticmethod
    def _feedback_bounds(g, marks):
        k = max(g)
        needed = [0] * (k + 1)
        exact = [False] * (k + 1)
        used = [0] * (k + 1)
        green = []
        free = []
        for i, mark in enumerate(marks):
            c = g[i]
            if mark == "1" and exact[c]:
                return None
            if mark == "0":
                exact[c] = True
            else:
                needed[c] += 1
            if mark == "2":
                green.append(i)
                used[c] += 1
            else:
                free.append(i)
        return _FeedbackBounds(tuple(needed), tuple(exact), tuple(green), tuple(free), tuple(used))

    @staticmethod
    def _count_radius(g, s, radius, bounds):
        free = bounds.free
        distance = sum(g[i] != s[i] for i in bounds.green) + sum(g[i] == s[i] for i in free)
        k = len(bounds.needed) - 1
        exact_bounds = tuple((c, bounds.needed[c]) for c in range(1, k + 1) if bounds.exact[c])

        @cache
        def visit(j, d, counts):
            if d > radius or d + len(free) - j < radius:
                return 0
            if any(counts[c] > need for c, need in exact_bounds):
                return 0
            if j == len(free):
                return int(d == radius and all(n >= need for n, need in zip(counts, bounds.needed)))

            i = free[j]
            banned, target = g[i], s[i]
            prepaid = banned == target
            total = 0
            for c in range(1, k + 1):
                if c == banned:
                    continue
                incremented = counts[:c] + (counts[c] + 1,) + counts[c + 1:]
                total += visit(j + 1, d + int(not prepaid and c != target), incremented)

            # Letters outside the guess change no tracked count.
            if prepaid:
                total += (26 - k) * visit(j + 1, d, counts)
            elif target == 0:
                total += visit(j + 1, d, counts)
                total += (25 - k) * visit(j + 1, d + 1, counts)
            else:
                total += (26 - k) * visit(j + 1, d + 1, counts)
            return total

        total = visit(0, distance, bounds.initial_counts)
        visit.cache_clear()
        return total


@dataclass(frozen=True)
class Noise:
    p: float = 0
    q: float = 0
    K: int = 3

    def __post_init__(self):
        if not (0 <= self.p <= 1 and 0 <= self.q <= 1 and self.p + self.q <= 1):
            raise ValueError("Noise probabilities must be nonnegative and sum to at most one.")
        if not isinstance(self.K, int) or self.K < 0:
            raise ValueError("The forced window must be a nonnegative integer.")

    @property
    def p0(self):
        return 1 - (self.p + self.q)

    def mix(self, row):
        l0, l1, l2 = row
        return self.p0 * l0 + self.p * l1 + self.q * l2


def prefix_likelihood(rows, noise):
    """Combine observed likelihoods under the modified first-K radius schedule."""
    t = len(rows)
    if not 1 <= t <= noise.K:
        raise ValueError("The observed prefix must contain between one and K turns.")
    p0, p, q = noise.p0, noise.p, noise.q
    clean_prefix = [1.0] * (t + 1)
    clean_suffix = [1.0] * (t + 1)
    all_clean = 1.0
    some_noise = 0.0

    for j, (l0, l1, l2) in enumerate(rows):
        clean = p0 * l0
        noisy = p * l1 + q * l2
        some_noise = some_noise * (clean + noisy) + all_clean * noisy
        all_clean *= clean
        clean_prefix[j + 1] = clean_prefix[j] * l0
    for j in range(t - 1, -1, -1):
        clean_suffix[j] = clean_suffix[j + 1] * rows[j][0]

    replaced = fsum(
        (l1 if p + q == 0 else (p * l1 + q * l2) / (p + q))
        * clean_prefix[j] * clean_suffix[j + 1]
        for j, (_, l1, l2) in enumerate(rows)
    )

    # Split the base likelihood by whether any observed turn was noisy.
    # This applies the prefix correction without subtracting near-equal terms.
    return some_noise + all_clean * (1 - p0 ** (noise.K - t) * t / noise.K) + p0 ** noise.K * replaced / noise.K


@dataclass(frozen=True)
class Snapshot:
    history: tuple[tuple[str, str], ...]
    probabilities: tuple[float, ...]
    _prefix_rows: tuple[tuple[tuple[float, ...], ...], ...] = ()
    _prefix_weights: tuple[float, ...] = ()

    @cached_property
    def active_indices(self):
        return tuple(i for i, mass in enumerate(self.probabilities) if mass > 0)

    @cached_property
    def map_index(self):
        return max(self.active_indices, key=self.probabilities.__getitem__)


class Model:
    def __init__(self, words, *, p=0, q=0, K=3, counter=None):
        self.words = tuple(words)
        if not self.words:
            raise ValueError("Provide at least one candidate.")
        for word in self.words:
            check_word(word)
        self._indices = {word: i for i, word in enumerate(self.words)}
        if len(self._indices) != len(self.words):
            raise ValueError("Candidate words must be distinct.")
        self._letters = tuple(tuple(ord(letter) - ord("a") for letter in set(word)) for word in self.words)
        self.noise = Noise(p, q, K)
        self.counter = counter if counter is not None else FeedbackCounter()
        self._radius_weights = (self.noise.p0, p, q)
        self._prefix_radii = (self.noise.p0 > 0, p > 0 or p + q == 0, q > 0)
        self._partitions = {}

    def _check_candidate(self, word):
        if word not in self._indices:
            raise ValueError("Choose a word from the candidate list.")

    def initial(self):
        return Snapshot((), (1 / len(self.words),) * len(self.words))

    def _partition(self, guess, indices):
        previous = self._partitions.get(guess)
        if previous is None or previous[0] != indices:
            previous = (indices, self.counter.partition(guess, self.words, indices))
            self._partitions[guess] = previous
        return previous[1]

    def _prefix_update(self, state, guess, marks):
        g, groups = self._partition(guess, state.active_indices)
        row = [None] * len(self.words)
        for s, indices in groups:
            value = self.counter._radius_likelihoods(g, marks, s, self._prefix_radii)
            for i in indices:
                row[i] = value

        rows = state._prefix_rows + (tuple(row),)
        prefix_weights = {}
        weights = [0.0] * len(self.words)
        for i in state.active_indices:
            candidate_rows = tuple(row[i] for row in rows)
            if candidate_rows not in prefix_weights:
                prefix_weights[candidate_rows] = prefix_likelihood(candidate_rows, self.noise)
            weights[i] = prefix_weights[candidate_rows]
        return rows, tuple(weights)

    def observe(self, state, guess, marks):
        self._check_candidate(guess)
        check_marks(marks)
        history = state.history + ((guess, marks),)
        rows = ()
        prefix_weights = ()
        if len(history) <= self.noise.K:
            rows, prefix_weights = self._prefix_update(state, guess, marks)
            weights = prefix_weights
        else:
            g, groups = self._partition(guess, state.active_indices)
            weights = [0.0] * len(self.words)
            for s, indices in groups:
                likelihood = self.counter._mixed_likelihood(g, marks, s, self._radius_weights)
                for i in indices:
                    weights[i] = state.probabilities[i] * likelihood
        total = fsum(weights)
        if total <= 0:
            raise ValueError("No candidate explains this observation under the current noise model.")
        return Snapshot(history, tuple(weight / total for weight in weights), rows, prefix_weights)

    def inspect(self, state, candidate):
        self._check_candidate(candidate)
        if not state.history:
            return None
        guess, marks = state.history[-1]
        counts = self.counter.counts(guess, marks, candidate)
        by_radius = tuple(count / size for count, size in zip(counts, SPHERE_SIZES))
        in_prefix = len(state.history) <= self.noise.K
        return {
            "guess": guess,
            "marks": marks,
            "counts": counts,
            "by_radius": by_radius,
            "in_prefix": in_prefix,
            "weight": state._prefix_weights[self._indices[candidate]] if in_prefix else self.noise.mix(by_radius),
        }

    def clean_buckets(self, state, guess):
        self._check_candidate(guess)
        groups = {}
        for i in state.active_indices:
            word = self.words[i]
            groups.setdefault(feedback(word, guess), []).append((word, state.probabilities[i]))
        rows = [
            {"marks": marks, "mass": fsum(mass for _, mass in group), "words": [word for word, _ in group]}
            for marks, group in groups.items()
        ]
        return sorted(rows, key=lambda row: (-row["mass"], row["marks"]))

    def letter_marginals(self, state):
        """Posterior probability that each letter occurs at least once."""
        masses = [0.0] * len(ALPHABET)
        for i in state.active_indices:
            mass = state.probabilities[i]
            for letter in self._letters[i]:
                masses[letter] += mass
        return dict(zip(ALPHABET, masses))

    def feedback_distributions(self, guess, indices):
        self._check_candidate(guess)
        g, groups = self._partition(guess, indices)
        distributions = {}
        for s, members in groups:
            column = self.counter.distribution(g, s, self._radius_weights)
            for i in members:
                distributions[i] = column
        return tuple(distributions[i] for i in indices)


class Oracle:
    """Keep a sampled effective secret per turn, independent of the guesses."""

    def __init__(self, secret, noise, rng=None):
        check_word(secret)
        self._secret = secret
        self._noise = noise
        self._rng = rng if rng is not None else Random()
        radii = [self._radius() for _ in range(noise.K)]
        self._forced_index = None
        if radii and not any(radii):
            j = self._rng.randrange(noise.K)
            radii[j] = 1 if noise.p + noise.q == 0 or self._rng.random() < noise.p / (noise.p + noise.q) else 2
            self._forced_index = j
        self._effective = [self._perturb(radius) for radius in radii]

    def _radius(self):
        draw = self._rng.random()
        if draw < self._noise.p:
            return 1
        if draw < self._noise.p + self._noise.q:
            return 2
        return 0

    def _perturb(self, radius):
        letters = list(self._secret)
        for i in self._rng.sample(range(5), radius):
            old = ALPHABET.index(letters[i])
            new = self._rng.randrange(25)
            letters[i] = ALPHABET[new if new < old else new + 1]
        return "".join(letters)

    def observe(self, guess, index):
        check_word(guess)
        if not isinstance(index, int) or index < 0:
            raise ValueError("The observation index must be nonnegative.")
        while len(self._effective) <= index:
            self._effective.append(self._perturb(self._radius()))
        return feedback(self._effective[index], guess)

    def trace(self, observed_turns):
        turns = []
        for i, effective in enumerate(self._effective[:observed_turns]):
            changes = [
                {"position": j, "before": before, "after": after}
                for j, (before, after) in enumerate(zip(self._secret, effective), 1)
                if before != after
            ]
            turns.append({
                "turn": i + 1,
                "effective": effective,
                "radius": len(changes),
                "forced": i == self._forced_index,
                "changes": changes,
            })
        return {"secret": self._secret, "turns": turns}
