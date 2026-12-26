"""JSON boundary between the Python engine and the browser controls."""

import json
from bisect import bisect_left
from heapq import nlargest
from math import fsum
from pathlib import Path
from random import shuffle

from core.engine import FeedbackCounter, Model, Oracle
from core.policy import Policy

ROOT = Path(__file__).resolve().parents[1]
WORDS = tuple((ROOT / "words.txt").read_text(encoding="utf-8-sig").split())
ADVERSARIAL = json.loads((ROOT / "core" / "adversarial.json").read_text(encoding="utf-8"))
POOLS = {
    "full": (WORDS, None),
    "adversarial": (tuple(ADVERSARIAL["candidate_words"]), ADVERSARIAL["secret_word"]),
}
WORD_SUGGESTIONS = 20
VISIBLE_CONTENDERS = 6
CONTENDER_ODDS = 4
PROBLEMS = {
    item["id"]: item
    for item in json.loads(
        (ROOT / "core" / "problems.json").read_text(encoding="utf-8")
    )
}


class Session:
    def __init__(self):
        self.counter = FeedbackCounter()
        self._profiles = {}
        self._openings = {}
        self._remaining_secrets = []

    @staticmethod
    def presets():
        return [{"id": problem["id"], "title": problem["title"]} for problem in PROBLEMS.values()]

    def find_words(self, prefix):
        prefix = prefix.strip().lower()
        if not prefix or len(prefix) > 5 or not (prefix.isascii() and prefix.isalpha()):
            return []
        start = bisect_left(self.sorted_words, prefix)
        return [word for word in self.sorted_words[start:start + WORD_SUGGESTIONS] if word.startswith(prefix)]

    @property
    def state(self):
        return self.states[-1]

    def start(self, preset, mode, pool="full"):
        if preset not in PROBLEMS or pool not in POOLS or mode not in ("manual", "simulate"):
            raise ValueError("Choose a supported problem and mode.")
        self.profile = (pool, preset)
        self.problem = PROBLEMS[preset]
        self.mode = mode
        words, fixed_secret = POOLS[pool]
        if self.profile not in self._profiles:
            model = Model(words, **self.problem["noise"], counter=self.counter)
            self._profiles[self.profile] = (model, Policy(model))
        self.model, self.policy = self._profiles[self.profile]
        self.word_index = {word: i for i, word in enumerate(words)}
        self.sorted_words = sorted(words)
        self.states = [self.model.initial()]
        self.guess_leaders = []
        self.recommendations = [self._openings.get(self.profile)]
        self.submission = None
        self.secret = None
        if mode == "simulate":
            self.secret = fixed_secret
            if self.secret is None:
                if not self._remaining_secrets:
                    self._remaining_secrets = list(words)
                    shuffle(self._remaining_secrets)
                self.secret = self._remaining_secrets.pop()
        self.oracle = Oracle(self.secret, self.model.noise) if self.secret is not None else None
        return {"problem": {**self.problem, "word_count": len(words)}, "view": self.view()}

    def view(self):
        before = self.states[-2] if len(self.states) > 1 else self.state
        decision = None
        if self.submission is None:
            decision = self.recommendations[-1]
            if decision is None:
                streak = 1
                for leader in reversed(self.guess_leaders):
                    if leader != self.state.map_index:
                        break
                    streak += 1
                decision = self.policy.decide(self.state, streak)
                self.recommendations[-1] = decision
                if not self.state.history:
                    self._openings[self.profile] = decision
        leader = self.state.map_index
        confidence = self.state.probabilities[leader]
        highest = nlargest(VISIBLE_CONTENDERS, self.state.active_indices, key=self.state.probabilities.__getitem__)
        contenders = [i for i in highest if self.state.probabilities[i] >= confidence / CONTENDER_ODDS]
        shown = set(contenders)
        other_mass = fsum(self.state.probabilities[i] for i in self.state.active_indices if i not in shown)
        return {
            "history": [{"guess": g, "marks": f} for g, f in self.state.history],
            "leader": self.model.words[leader],
            "confidence": confidence,
            "posterior": [
                {"word": self.model.words[i], "before": before.probabilities[i], "after": self.state.probabilities[i]}
                for i in contenders
            ],
            "contender_odds": CONTENDER_ODDS,
            "other_mass": other_mass,
            "active_count": len(self.state.active_indices),
            "letter_marginals": self.model.letter_marginals(self.state),
            "decision": decision,
            "submission": self.submission,
        }

    def _record(self, guess, marks):
        updated = self.model.observe(self.state, guess, marks)
        self.guess_leaders.append(self.state.map_index)
        self.states.append(updated)
        self.recommendations.append(None)
        return self.view()

    def back(self):
        if self.submission is not None:
            self.submission = None
        elif len(self.states) > 1:
            self.states.pop()
            self.guess_leaders.pop()
            self.recommendations.pop()
        return self.view()

    def observe(self, guess, marks):
        if self.submission is not None:
            raise ValueError("This puzzle has ended.")
        if guess not in self.word_index:
            raise ValueError("Choose a word from the candidate list.")
        if self.oracle is not None:
            marks = self.oracle.observe(guess, len(self.state.history))
        return self._record(guess, marks)

    def submit(self, word):
        if self.submission is not None:
            raise ValueError("This puzzle has ended.")
        if word not in self.word_index:
            raise ValueError("Choose a word from the candidate list.")
        self.submission = {
            "word": word,
            "correct": None if self.secret is None else word == self.secret,
        }
        return self.view()

    def noise_trace(self):
        if self.oracle is None:
            return None
        return self.oracle.trace(len(self.state.history))

    def inspect(self, candidate):
        if candidate not in self.word_index:
            raise ValueError("Choose a word from the word pool.")
        i = self.word_index[candidate]
        before = self.states[-2] if len(self.states) > 1 else self.state
        return {
            "before": before.probabilities[i],
            "after": self.state.probabilities[i],
            "likelihood": self.model.inspect(self.state, candidate),
        }


_session = Session()
_operations = {
    "presets": _session.presets,
    "find_words": _session.find_words,
    "start": _session.start,
    "back": _session.back,
    "observe": _session.observe,
    "submit": _session.submit,
    "noise_trace": _session.noise_trace,
    "inspect": _session.inspect,
}


def dispatch(operation, payload):
    try:
        return json.dumps({"value": _operations[operation](**json.loads(payload))})
    except ValueError as error:
        return json.dumps({"error": str(error)})
