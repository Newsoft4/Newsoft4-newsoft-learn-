"""Similarity check for assignments.

Compares a piece of writing with other writing held on Learn App: other
students' answers to the same assignment and the readings of the same course.
It does not search the internet or published books, and it does not decide
whether anything is plagiarism: it shows where the wording is the same, for a
person to judge.
"""

import re

WORD = re.compile(r"[^\W_]+(?:['’][^\W_]+)?")
RUN = 5  # words in a row that must be the same to count as a match
SHOW = 8  # shortest matching passage worth showing
STUDENT_WORDS = 2500
STUDENT_CHECKS = 3
SHORTEST = 20


def tokens(text):
    return WORD.findall(text or "")


def count(text):
    return len(tokens(text))


def _runs(words):
    low = [w.lower().replace("’", "'") for w in words]
    return [" ".join(low[i : i + RUN]) for i in range(len(low) - RUN + 1)]


class Library:
    """The writing to compare against, indexed once."""

    def __init__(self, ignore=""):
        self.index = {}
        self.sources = []
        self.ignore = set(_runs(tokens(ignore)))

    def add(self, key, label, text):
        number = len(self.sources)
        self.sources.append((key, label))
        for run in set(_runs(tokens(text))) - self.ignore:
            self.index.setdefault(run, set()).add(number)

    def compare(self, text, skip=()):
        """How much of `text` matches the library, leaving out the sources in
        `skip` (the writer's own work)."""
        words = tokens(text)
        total = len(words)
        result = {"words": total, "percent": 0, "sources": []}
        if total < RUN:
            return result
        skip = {n for n, (key, _) in enumerate(self.sources) if key in skip}
        any_hit = [False] * total
        hits = {}
        for i, run in enumerate(_runs(words)):
            for number in self.index.get(run, ()):
                if number in skip:
                    continue
                marks = hits.setdefault(number, [False] * total)
                for j in range(i, i + RUN):
                    marks[j] = any_hit[j] = True
        result["percent"] = round(100 * sum(any_hit) / total)
        for number, marks in hits.items():
            passages, start = [], None
            for i, hit in enumerate(marks + [False]):
                if hit and start is None:
                    start = i
                elif not hit and start is not None:
                    if i - start >= SHOW:
                        passage = " ".join(words[start : min(i, start + 60)])
                        passages.append(passage + (" …" if i - start > 60 else ""))
                    start = None
            key, label = self.sources[number]
            result["sources"].append(
                {
                    "key": key,
                    "label": label,
                    "percent": round(100 * sum(marks) / total),
                    "passages": passages[:6],
                    "more": max(len(passages) - 6, 0),
                }
            )
        result["sources"].sort(key=lambda s: -s["percent"])
        result["sources"] = [s for s in result["sources"] if s["percent"] or s["passages"]]
        return result


def level(percent):
    if percent >= 40:
        return "High"
    if percent >= 15:
        return "Some"
    return "Low"
