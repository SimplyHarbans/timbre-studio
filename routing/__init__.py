"""Advisory queue classifier. It has no booking, payment or approval capabilities."""
from collections import Counter
from functools import lru_cache
import json
import math
from pathlib import Path
import re
import unicodedata

LABELS = ("booking", "policy", "staff")
MIN_SIMILARITY = 0.12
MIN_MARGIN = 0.04


def _grams(text):
    """Use each within-word character trigram once, including both word boundaries."""
    words = re.findall(r"[^\W\d_]+", unicodedata.normalize("NFC", text.casefold()))
    grams = set()
    for token in words:
        if len(token) >= 3:
            padded = "^" + token + "$"
            grams.update(padded[i:i + 3] for i in range(len(token)))
    return grams


def _unit(values):
    norm = math.sqrt(math.fsum(x * x for x in values.values()))
    return {key: value / norm for key, value in values.items()} if norm else {}


def _vector(grams, weights):
    # Keep unseen trigrams in the length, so a single familiar fragment in noise
    # cannot have the same cosine score as a fully supported input.
    return _unit({g: weights.get(g, 1.0) for g in grams})


@lru_cache(maxsize=1)
def _fit():
    training = json.loads(Path(__file__).with_name("train.json").read_text(encoding="utf-8"))
    rows = [(label, _grams(message)) for label in LABELS
            for messages in training[label].values() for message in messages]
    counts = Counter(g for _, grams in rows for g in grams)
    weights = {g: 1 + math.log((len(rows) + 1) / (n + 1)) for g, n in counts.items()}
    totals = {label: Counter() for label in LABELS}
    for label, grams in rows:
        totals[label].update(_vector(grams, weights))
    return weights, {label: _unit(values) for label, values in totals.items()}


def _decision(message, *, min_margin=MIN_MARGIN):
    """Return (queue, abstained), separating uncertain cases from learned staff requests."""
    if not isinstance(message, str) or len(message) > 512:
        return "staff", True
    weights, centroids = _fit()
    vector = _vector(_grams(message), weights)
    scores = sorted(
        ((math.fsum(weight * center.get(g, 0) for g, weight in vector.items()), label)
         for label, center in centroids.items()), reverse=True)
    score, label = scores[0]
    if score < MIN_SIMILARITY or score - scores[1][0] < min_margin:
        return "staff", True
    return label, False


def suggest(message: str) -> str:
    """Recommend booking, policy or staff. A human must review consequential actions."""
    return _decision(message)[0]
