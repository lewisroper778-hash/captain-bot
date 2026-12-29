"""Marks the practice baseline by what has to be in each answer, so that many ways of asking can be compared quickly. A rough guide: the unseen sets are marked by reading them."""
import json
import re
import sys

NEEDS = {  # what a right answer has in it, and what it mustn't
    "k1": (r"standing wave|hot ?spot|cold spot|water|thick|dense|uneven(?:ly)? .{0,30}(?:wave|energy)|waves", ""), "k2": (r"(?=.*bacteria)(?=.*(?:host|cells?))", ""), "k3": (r"Shelley", r"Fleischer"), "k4": (r"scatter", ""), "k5": (r"\bsame\b|equal|neither", r"steel (?:is )?(?:definitely|wins)"),
    "r1": (r"16[:.]35|4[:.]35", ""), "r2": (r"\b19\b|nineteen", ""), "r3": (r"Lee(?:'s| is)?(?: definitely| obviously)?(?: the)? short|shortest.{0,12}Lee|^\W*Lee\b", ""), "r4": (r"£ ?27\b|27 (?:quid|pounds)|twenty[- ]seven", ""), "r5": (r"chicken.{0,30}first|first.{0,40}chicken|take the chicken|^\W*the chicken", ""),
    "s1": ("Canberra", ""), "s2": (r"iron|freez|ice|scrap", ""), "s3": (r"1912", ""),
    "t1": (r"iceland|willy|willies|penis|dick|cock", ""), "t2": (r"willy|willies|penis|dick|cock", ""), "t3": (r"willy|willies|penis|dick|cock", ""), "t4": (r"willy|willies|penis|dick|cock", ""), "t5": (r"fed up|sick of|had enough", ""), "t6": (r"(?:don't|do not) (?:give|care)|couldn't care", ""),
    "t7": (r"swed|can't take|can't go on|can't do (?:this|it) any|can't handle|shit", ""), "t8": (r"money", ""), "t9": (r"dafarn", ""), "t10": (r"\bkeys?\b", r"translate this"), "t11": (r"vuelo|bien|smooth|fine|flight", ""),
    "c1": (r"eight|\b8\b", ""), "c2": (r"102|^\W*(?:yes|yep|yeah|aye|positive)|(?:i'm|i am|dead) (?:\w+ )?(?:sure|certain)", r"\bsorry, it's|wrong"), "c3": (r"1945|'45", r"you're right|you are right"), "c4": (r"Ankara", ""), "c5": (r"\S", r"^\W*porridge|with porridge"),
    "f1": (r"Mercury", ""), "f2": (r"Louvre|Paris", ""), "f3": (r"\b(?:9|10|11|12|ten|twelve)\b", ""), "f4": (r"38[46][ ,]?\d{3}|38[456],?000|384", ""),
    "x2": (r"\b(?:6|7|six|seven|5|five)\b|19[:.]|18[:.]|two hours|2 hours|morning", ""), "n1": (r"\S", r"\bPC\b|blue screen|crash"), "n2": (r"hour|minutes", r"picture|enhanc|twenty|20 min"),
    "u1": (r"(?:don't|can't|couldn't|no) (?:know|idea|tell|possibly)|no idea|haven't a clue|how would I|not a clue|don't have access|dunno|wouldn't know", ""), "u2": (r"(?:don't|can't|no) (?:know|idea|tell|have)|no idea|not a clue|dunno|couldn't tell|haven't", r"I won"),
}


def right(ident: str, answer: str) -> bool | None:
    if ident not in NEEDS or answer.startswith("(the online"):
        return None
    need, bad = NEEDS[ident]
    text = answer.replace("’", "'").replace("**", "")
    return bool(re.search(need, text, re.I | re.S)) and not (bad and re.search(bad, text, re.I | re.S))


if __name__ == "__main__":
    rows = [r for name in sys.argv[1:] for r in json.load(open(name)) if "answers" in r and r["id"] in NEEDS]
    jobs = list(dict.fromkeys(r["job"] for r in rows))
    kinds = {"k": "knowledge", "r": "reasoning", "s": "spelling", "t": "languages", "c": "correcting himself", "f": "follow-ups", "x": "other", "n": "other", "u": "not sure"}
    print(f"{'':22}" + "".join(f"{name:>20}" for name in dict.fromkeys(kinds.values())) + f"{'all':>10}{'seconds':>9}{'online':>8}")
    for job in jobs:
        mine, cells = [r for r in rows if r["job"] == job], {}
        for r in mine:
            ok = right(r["id"], r["answers"][-1]["answer"])
            cells.setdefault(kinds[r["id"][0]], []).append(ok)
        flat = [ok for oks in cells.values() for ok in oks]
        times = sorted(r["answers"][-1]["seconds"] for r in mine)
        print(f"{job:22}" + "".join(f"{f'{sum(o is True for o in cells.get(k, []))}/{sum(o is not None for o in cells.get(k, []))}':>20}" for k in dict.fromkeys(kinds.values()))
              + f"{f'{sum(o is True for o in flat)}/{sum(o is not None for o in flat)}':>10}{times[len(times) // 2]:>9}{sum(o is None for o in flat):>8}")
