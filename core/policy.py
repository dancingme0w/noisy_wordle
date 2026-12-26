"""Reference guess and submission policy, with a trace for each decision."""

from collections import Counter, defaultdict
from functools import lru_cache
from heapq import nsmallest
from math import fsum, log, sqrt

from core.engine import _feedback

NOISY_CUTOFF = 0.9995
CHALLENGE_WEIGHTS = (1.0, 0.35, 0.75, 0.05)
clean_feedback = lru_cache(maxsize=131072)(_feedback)


class Policy:
    def __init__(self, model):
        self.model = model
        self._order = {word: i for i, word in enumerate(model.words)}
        letters = {word: set(word) for word in model.words}
        frequency = Counter(letter for distinct in letters.values() for letter in distinct)
        self.probes = sorted(
            model.words,
            key=lambda word: -(1000 * len(letters[word]) + sum(frequency[a] for a in letters[word])),
        )[:250]

    def _cutoff(self, turn):
        if self.model.noise.p + self.model.noise.q > 0:
            return NOISY_CUTOFF
        if turn >= 85:
            return 0.75
        if turn >= 50:
            return 0.90
        return 0.99

    @staticmethod
    def _support(state, indices):
        total = fsum(state.probabilities[i] for i in indices)
        return tuple((i, state.probabilities[i] / total) for i in indices)

    def _clean(self, guess, support, leader, want_largest=True):
        buckets = defaultdict(float)
        for i, mass in support:
            buckets[clean_feedback(self.model.words[i], guess)] += mass
        entropy = -fsum(mass * log(mass) for mass in buckets.values())
        leader_mass = buckets.get(clean_feedback(leader, guess), 0.0)
        return entropy, leader_mass, max(buckets.values()) if want_largest else 0.0

    def _shortlist(self, pool, support, leader, limit):
        return sorted(pool, key=lambda g: (-self._clean(g, support, leader, False)[0], self._order[g]))[:limit]

    def _buckets(self, guess, support):
        buckets = defaultdict(list)
        for i, mass in support:
            word = self.model.words[i]
            buckets[clean_feedback(word, guess)].append((word, mass))
        rows = [
            {"marks": marks, "mass": fsum(mass for _, mass in members),
             "count": len(members)}
            for marks, members in buckets.items()
        ]
        return sorted(rows, key=lambda row: (-row["mass"], row["marks"]))

    @staticmethod
    def _representatives(state, ranked, confidence, limit):
        active = state.active_indices
        if len(active) <= limit:
            return active
        top = limit * 3 // 4 if confidence >= 0.05 else limit // 2
        stride = limit - top
        return tuple(dict.fromkeys((*ranked[:top], *(active[j * len(active) // stride] for j in range(stride)))))

    def _noisy(self, guess, support, challenge):
        if not challenge and self.model.noise.p + self.model.noise.q == 0:
            best = defaultdict(float)
            for i, weight in support:
                marks = clean_feedback(self.model.words[i], guess)
                best[marks] = max(best[marks], weight)
            return (fsum(best.values()),)

        indices, weights = zip(*support)
        columns = self.model.feedback_distributions(guess, indices)
        expected = 0.0
        if not challenge:
            return (fsum(max(weight * likelihood for weight, likelihood in zip(weights, row))
                        for row in zip(*columns)),)

        roots = tuple(sqrt(weight) for weight in weights)
        root_sum = fsum(roots)
        flattened = tuple(0.55 * root / root_sum + 0.45 / len(weights) for root in roots)
        column_totals = tuple(map(fsum, columns))
        information = divergence = readiness = 0.0
        for row in zip(*columns):
            joint = tuple(weight * likelihood for weight, likelihood in zip(weights, row))
            marginal = fsum(joint)
            if marginal == 0:
                continue
            top = max(joint)
            expected += top
            if top >= NOISY_CUTOFF * marginal:
                readiness += marginal

            tilted_marginal = fsum(weight * likelihood for weight, likelihood in zip(flattened, row))
            information += fsum(weight * likelihood * log(likelihood / tilted_marginal)
                                for weight, likelihood in zip(flattened, row) if likelihood > 0)
            leader = row[0] / column_totals[0]
            for likelihood, mass in zip(row[1:], column_totals[1:]):
                other = likelihood / mass
                mixture = (leader + other) / 2
                if leader:
                    divergence += 0.5 * leader * log(leader / mixture)
                if other:
                    divergence += 0.5 * other * log(other / mixture)
        return information, divergence / (len(weights) - 1), readiness, expected

    @staticmethod
    def _score(word, *factors):
        score = fsum(value * weight for _, value, weight in factors)
        return word, score, factors

    def decide(self, state, streak):
        turn = len(state.history) + 1
        ranked = sorted(state.active_indices, key=lambda i: -state.probabilities[i])
        leader = self.model.words[ranked[0]]
        confidence = state.probabilities[ranked[0]]
        cutoff = self._cutoff(turn)
        context = {"confidence": confidence, "cutoff": cutoff, "leader": leader, "streak": streak}
        if confidence >= cutoff:
            return {
                **context, "action": "submit", "word": leader, "branch": "Submit cutoff",
                "reason": "The MAP word meets the posterior-confidence cutoff.",
                "scores": [],
            }

        top_words = tuple(self.model.words[i] for i in ranked[:96])
        base = tuple(dict.fromkeys((*top_words, *self.probes)))
        noisy = self.model.noise.p + self.model.noise.q > 0
        second = state.probabilities[ranked[1]] if len(ranked) > 1 else 0
        challenge = noisy and turn >= 8 and len(ranked) >= 2 and confidence >= 0.50 and (
            confidence >= 0.90 or len(ranked) <= 64
            or (streak >= 3 and second >= 0.08 and confidence <= 4 * second)
        )
        endgame = tuple(i for i in ranked if state.probabilities[i] > 0.001)

        if challenge:
            support = self._support(state, ranked[:6])
            support_words = tuple(self.model.words[i] for i, _ in support)
            pool = support_words if len(ranked) <= 64 else self._shortlist(
                tuple(dict.fromkeys((*support_words, *base))), support, leader, 40
            )
            scores = []
            for guess in pool:
                terms = self._noisy(guess, support, challenge=True)
                scores.append(self._score(guess, *zip(("I", "J", "R", "E"), terms, CHALLENGE_WEIGHTS)))
            branch = "Noisy MAP challenge"
            formula = "I + 0.35 J + 0.75 R + 0.05 E"
            reason = "Ranks guesses by information, separation of leading candidates, and readiness to submit."
        elif confidence >= 0.85 and 2 <= len(endgame) <= 24:
            support = self._support(state, endgame)
            support_words = tuple(self.model.words[i] for i, _ in support)
            pool = self.model.words if len(self.model.words) <= 32 else self._shortlist(
                tuple(dict.fromkeys((*support_words, *base))), support, leader, 32
            )
            scores = [self._score(g, ("E", self._noisy(g, support, challenge=False)[0], 1.0)) for g in pool]
            branch = "Small support endgame"
            formula = "E = expected next MAP confidence"
            reason = "Prefers a guess expected to leave the most confident leading candidate after feedback."
        elif not noisy and 0 < self.model.noise.K < turn and turn >= 4 and 2 <= len(ranked) <= 512:
            support = self._support(state, state.active_indices)
            active_letters = set().union(*(set(self.model.words[i]) for i, _ in support))
            by_pattern = {}
            scores = []
            for guess in self.model.words:
                pattern = tuple(letter if letter in active_letters else "" for letter in guess)
                if pattern not in by_pattern:
                    by_pattern[pattern] = self._clean(guess, support, leader)
                entropy, _, largest = by_pattern[pattern]
                scores.append(self._score(guess, ("H", entropy, 1.0), ("largest", largest, -0.75)))
            branch = "Clean split"
            formula = "H − 0.75 × largest bucket"
            reason = "The forced window is over. This guess splits the remaining candidates by clean feedback."
        else:
            initial = self._support(state, self._representatives(state, ranked, confidence, 384))
            support = self._support(state, self._representatives(state, ranked, confidence, 960))
            pool = tuple(dict.fromkeys((*top_words, *self.probes[:96])))
            shortlist = self._shortlist(pool, initial, leader, 16)
            penalty = 0.0 if confidence < 0.50 else 0.35 if confidence < 0.85 else 1.25
            scores = []
            for guess in shortlist:
                entropy, leader_mass, _ = self._clean(guess, support, leader, False)
                scores.append(self._score(guess, ("H", entropy, 1.0), ("map_bucket", leader_mass, -penalty)))
            branch = "Staged clean entropy"
            formula = f"H − {penalty:g} × MAP bucket"
            reason = "Prefers guesses that split posterior mass into different feedback buckets."

        best = nsmallest(5, scores, key=lambda row: (-row[1], self._order[row[0]]))
        winner = best[0][0]
        displayed_scores = [
            {
                "word": word,
                "score": score,
                "factors": [
                    {"name": name, "value": value, "weight": weight, "contribution": value * weight}
                    for name, value, weight in factors
                ],
            }
            for word, score, factors in best
        ]
        clean_scores = branch in ("Clean split", "Staged clean entropy")
        return {
            **context, "action": "guess", "word": winner, "branch": branch,
            "reason": reason, "formula": formula, "scores": displayed_scores, "scored_count": len(scores),
            "support_size": len(support), "buckets": self._buckets(winner, support) if clean_scores else [],
            "prefix_approximation": not clean_scores and turn <= self.model.noise.K,
        }
