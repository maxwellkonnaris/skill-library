"""BM25F for skill names and descriptions. Keep in sync with ranking.mjs."""

import json
import math
import re
from collections import Counter
from pathlib import Path

RULES = json.loads(Path(__file__).with_name("search_terms.json").read_text(encoding="utf8"))
STOP = set(RULES["stop"].split())


def normalize(text):
    return " ".join(re.findall(r"[^\W_]+", text.lower()))


def stem(word):
    if word in RULES["stems"]:
        return RULES["stems"][word]
    if len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is", "ics")):
        word = word[:-1]
    return RULES["stems"].get(word, word)


def tokens(text):
    return [stem(w) for w in text.split() if w not in STOP]


def query_terms(phrase):
    def expand(text):
        for key, replacement in RULES["phrases"].items():
            text = text.replace(f" {key} ", f" {replacement} ")
        return text

    words = tokens(expand(f" {phrase} "))
    return list(dict.fromkeys(expand(" " + " ".join(words) + " ").split()))


def rank(rows, query):
    if not query.strip() or not rows:
        return rows
    literal = query.strip().lower()
    phrase = normalize(query)
    if not phrase:
        return []
    terms = query_terms(phrase)
    frequencies = Counter()
    matches = []
    names = descriptions = 0
    for row in rows:
        name = normalize(row["name"])
        a = tokens(name)
        b = tokens(normalize(row["description"]))
        names += len(a)
        descriptions += len(b)
        counts = {t: (a.count(t), b.count(t)) for t in terms if t in a or t in b}
        frequencies.update(counts.keys())
        exact = row["name"].lower() == literal
        if counts or exact:
            matches.append((row, exact, len(a), len(b), counts))

    n = len(rows)
    idf = {t: math.log1p((n - df + 0.5) / (df + 0.5)) for t, df in frequencies.items()}

    def key(item):
        row, exact, la, lb, counts = item
        score = 0
        for term, (a, b) in counts.items():
            # Normalize each field separately before saturating the weighted frequency.
            tf = 4 * a / (0.25 + 0.75 * la * n / (names or 1))
            tf += b / (0.25 + 0.75 * lb * n / (descriptions or 1))
            score += idf[term] * 2.2 * tf / (1.2 + tf)
        # At most 8% separates equally relevant results. Old snapshots only had score.
        evidence = row.get("value", 0)
        return exact, score * (1 + evidence * 0.0008), row.get("value", row.get("score") or 0)

    return [item[0] for item in sorted(matches, key=key, reverse=True)]
