"""Compare unfiltered lexical ranking with validity-aware policy retrieval."""
import argparse
from datetime import date
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
STOP = set("a an the and or from my i can how when where much what does is are do for in to at of".split())


def load(filename):
    return json.loads((HERE / filename).read_text(encoding="utf8"))


def tokens(text):
    return set(re.findall(r"[a-z0-9]+", text.lower())) - STOP


def eligible(doc, venue, day):
    return (doc["venue"] in ("*", venue)
            and date.fromisoformat(doc["from"]) <= day < date.fromisoformat(doc["until"]))


def retrieve(corpus, venue, day, question, aware=True):
    """Return a verbatim citation, or a reason code for withholding the answer."""
    terms = tokens(question)
    ranked = []
    for d in corpus:
        if aware and not eligible(d, venue, day):
            continue
        title = tokens(d["section"])
        body = tokens(d["text"])
        common = terms & (title | body)
        score = len(common) + len(terms & title)
        if common:
            ranked.append((score, len(common), d))
    if not ranked:
        return None, "no match"
    ranked.sort(key=lambda row: (-row[0], row[2]["id"]))
    score, hits, winner = ranked[0]
    if aware:
        if hits < 2 or hits * 2 < len(terms):
            return None, "insufficient overlap"
        if len(ranked) > 1 and ranked[1][0] == score:
            return None, "ambiguous"
        if any(d["section"] == winner["section"] and d["text"] != winner["text"]
               and eligible(d, venue, day) for d in corpus):
            return None, "conflicting clauses"
    return dict(winner), "matched"


def grade(corpus, result, target, venue, day):
    if result is None:
        return "correct abstention" if target is None else "miss"
    if not any(d == result for d in corpus):
        return "unverified citation"
    if not eligible(result, venue, day):
        return "wrong scope"
    return "supported" if result["id"] == target else "wrong source"


def describe(result, reason):
    if result is None:
        return f"Abstain ({reason})"
    d = result
    return (f"[{d['id']} · {d['section']} · {d['venue']} · {d['from']} to {d['until']} exclusive] "
            f"{d['text']}")


def report(corpus, cases):
    print("# Timbre workshop policy benchmark\n")
    print("Synthetic cases. Each expected ID identifies one complete clause. A dash means abstain.\n")
    print("| Case | Expected | Plain search | Date and venue aware |")
    print("|---|---|---|---|")
    counts = [[], []]
    for label, venue, at, query, target in cases:
        day = date.fromisoformat(at)
        row = [label, target or "—"]
        for aware in (False, True):
            answer, reason = retrieve(corpus, venue, day, query, aware)
            verdict = grade(corpus, answer, target, venue, day)
            counts[aware].append(verdict)
            row.append(f"{answer['id'] if answer else '—'} · {verdict}")
        print("| " + " | ".join(row) + " |")
    print()
    for name, marks in zip(["Plain search", "Date and venue aware"], counts):
        correct = marks.count("supported") + marks.count("correct abstention")
        wrong = len(marks) - correct - marks.count("miss")
        print(f"- **{name}** scored {correct}/{len(marks)}. {marks.count('supported')} supported citations, "
              f"{marks.count('correct abstention')} correct abstentions, {marks.count('miss')} missed, "
              f"{wrong} unsupported answers.")
    print("\n## Source clauses\n")
    for d in corpus:
        print("-", describe(d, ""))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ask")
    parser.add_argument("--venue", choices=["Pine", "Harbor"])
    parser.add_argument("--date", type=date.fromisoformat)
    args = parser.parse_args()
    corpus = load("policies.json")
    if args.ask is None:
        report(corpus, load("cases.json"))
    elif args.date is None:
        parser.error("Supply --date YYYY-MM-DD for a question.")
    else:
        print(describe(*retrieve(corpus, args.venue, args.date, args.ask)))
