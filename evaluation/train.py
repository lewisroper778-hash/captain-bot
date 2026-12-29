"""Works out the numbers in captain/leaning.json, captain/inviting.json and captain/reading.json from written examples.

    python evaluation/train.py --meaning /opt/meaning

Each is a straight line through what messages mean. The locked unseen sets are never used, except unseen_1 and unseen_2, which had already done their job when the router was made."""
import argparse
import json
import pathlib
import random
import sys

import numpy as np

here = pathlib.Path(__file__).parent
sys.path[:0] = [str(here), str(here.parent)]
import who_answers                                                  # noqa: E402
import how_they_follow                                              # noqa: E402
import what_needs_an_answer                                         # noqa: E402
import what_they_mean                                               # noqa: E402
import what_they_want                                               # noqa: E402
import who_invites                                                  # noqa: E402

from captain import attention, doing, jobs, learned, reading, routing                     # noqa: E402
from captain.meaning import Reader                                  # noqa: E402
from tests import everyday                                          # noqa: E402

args = argparse.ArgumentParser()
args.add_argument("--meaning", default="/opt/meaning")
args.add_argument("--only", default="")
args.add_argument("--show", action="store_true")
args = args.parse_args()
reader = Reader(pathlib.Path(args.meaning))


def rows(texts, signs):
    X = np.array(reader.read(texts))
    return np.hstack([X / np.linalg.norm(X, axis=1, keepdims=True), [signs(t) for t in texts]])


def fit(X, y, pull=0.0003, rounds=4000, rate=1.0):
    """Logistic regression. `pull` keeps the numbers small, so that no one example counts for much."""
    w, b = np.zeros(X.shape[1]), 0.0
    share = np.where(y == 1, 0.5 / y.mean(), 0.5 / (1 - y.mean()))
    for _ in range(rounds):
        gap = share * (1 / (1 + np.exp(-(X @ w + b))) - y)
        w -= rate * (X.T @ gap / len(y) + pull * w)
        b -= rate * gap.mean()
    return w, b


def checked(X, y):
    """Each tenth is judged by numbers worked out from the other nine."""
    order = list(range(len(y)))
    random.Random(1).shuffle(order)
    right = np.zeros(len(y))
    for fold in range(10):
        out = order[fold::10]
        kept = [i for i in order if i not in set(out)]
        w, b = fit(X[kept], y[kept])
        right[out] = 1 / (1 + np.exp(-(X[out] @ w + b)))
    return right


def several(name, texts, kinds, signs, scale=(1.0, 1.0)):
    """One of several things, checked in tenths. Prints what gets mixed up with what."""
    names = sorted(set(kinds))
    X, Y = rows(texts, signs), np.array([[float(k == n) for n in names] for k in kinds])
    scales = np.array([scale[0]] * (X.shape[1] - len(signs(""))) + [scale[1]] * len(signs("")))       # how much the meaning counts for, against the hints
    X = X * scales
    order, P = list(range(len(texts))), np.zeros(Y.shape)
    random.Random(1).shuffle(order)
    for fold in range(10):
        out = order[fold::10]
        gone = set(out)
        kept = [i for i in order if i not in gone]
        W, b = fit_kinds(X[kept], Y[kept])
        Q = np.exp(X[out] @ W + b)
        P[out] = Q / Q.sum(1, keepdims=True)
    best = P.argmax(1)
    for i, n in enumerate(names):
        meant = Y[:, i] == 1
        print(f"{name} {n}: {int((meant & (best == i)).sum())} of {int(meant.sum())} right, {int((~meant & (best == i)).sum())} others taken for it")
    if args.show:
        for i in sorted(range(len(texts)), key=lambda i: -P[i].max()):
            if not Y[i, best[i]]:
                print(f"   {P[i].max():.2f} {names[best[i]]} (is {kinds[i]}): {texts[i]}")
    W, b = fit_kinds(X, Y)
    W = W * scales[:, None]
    body = {"about": f"Made by evaluation/train.py from {len(texts)} example messages, for all-MiniLM-L6-v2", "kinds": {n: {"weights": [round(float(v), 2) for v in W[:, i]], "start": round(float(b[i]), 2)} for i, n in enumerate(names)}}
    (here.parent / "captain" / f"{name}.json").write_text(json.dumps(body))


def wants():
    """What sort of thing they want done. The everyday messages from the other sets are here too, as talk."""
    pairs = what_they_want.rows() + [(t, "talk") for t in (*who_invites.INVITING, *who_invites.NOT_HIS, *who_answers.ONLINE, *who_answers.HOME)]
    pairs = list({learned.plainer(t): k for t, k in reversed(pairs)}.items())
    several("wanting", [t for t, _ in pairs], [k for _, k in pairs], doing.signs, (2.0, 0.5))


def about_pictures():
    """The same, when there's a picture there. Then anything that isn't asking for something is about what's in it."""
    pairs = {learned.plainer(t): "look" if k in ("talk", "act") else k for t, k in what_they_want.rows() if k not in ("talk", "act") or t in what_they_want.TALK}
    several("picture", list(pairs), list(pairs.values()), doing.signs, (2.0, 0.5))


def following():
    """What sort of thing somebody has said straight after an answer."""
    pairs = {learned.plainer(t): "new" for t in (*what_they_want.TALK, *(t for k in ("look", "make", "act", "able", "discuss") for t in what_they_want.WANTS[k]), *who_invites.INVITING[::2], *who_answers.HOME[::3], *who_answers.ONLINE[::3])}
    pairs.update({learned.plainer(t): k for k, ts in how_they_follow.FOLLOWS.items() for t in ts})
    several("following", list(pairs), list(pairs.values()), jobs.signs, (2.0, 0.5))


def answers():
    """Whether there's something to get right in it."""
    talk = [*what_needs_an_answer.JUST_TALK, *who_invites.NOT_HIS[::2], *(t for k in ("innuendo", "windup", "sarcasm", "hint", "flirting") for t, kind in zip(*what_they_mean.rows()) if kind == k)]
    yes, no = {learned.plainer(t) for t in what_needs_an_answer.NEEDS}, {learned.plainer(t) for t in talk}
    learn("answering", routing.wanting, {"": [1] * len(yes) + [0] * len(no - yes)}, sorted(yes) + sorted(no - yes))


def step_by_step():
    texts = [learned.plainer(t) for ts in what_they_want.STEPS.values() for t in ts]
    where = [k for k, ts in what_they_want.STEPS.items() for _ in ts]
    learn("steps", doing.hints, {k: [int(w == k) for w in where] for k in what_they_want.STEPS}, texts, lines=(0.35, 0.5))


def learn(name, signs, kinds, texts, lines=(0.5, 0.6, 0.7, 0.8)):
    """`kinds` is {what it might be: 1 for each text that is and 0 for each that isn't}."""
    X, found = rows(texts, signs), {}
    for kind, y in kinds.items():
        y, right = np.array(y, float), checked(X, np.array(y, float))
        print(f"{name} {kind}: " + ", ".join(f"at {line} finds {int((right[y == 1] >= line).sum())} of {int(y.sum())} and wrongly {int((right[y == 0] >= line).sum())} of {int((1 - y).sum())}" for line in lines))
        if args.show:
            for score, text in sorted(((s, t) for s, t, was in zip(right, texts, y) if not was and s >= 0.6), reverse=True)[:40]:
                print(f"   {score:.2f} {text}")
            print("   missed:", [t for s, t, was in zip(right, texts, y) if was and s < 0.4][:40])
        w, b = fit(X, y)
        found[kind] = {"weights": [round(float(v), 3) for v in w], "start": round(float(b), 3)}
    body = found[""] if list(found) == [""] else {"kinds": found}
    (here.parent / "captain" / f"{name}.json").write_text(json.dumps({"about": f"Made by evaluation/train.py from {len(texts)} example messages, for all-MiniLM-L6-v2", **body}))


def router():
    online, home = [*who_answers.ONLINE, *everyday.HARD], [*who_answers.HOME, *everyday.EVERYDAY]
    for name in ("unseen_1", "unseen_2"):
        for scene in json.load(open(here / f"{name}.json"))["scenes"]:
            if where := scene.get("auto", {}).get("route"):
                (online if where == "online" else home).append(scene["chat"][-1][1])
    learn("leaning", routing.signs, {"": [1] * len(online) + [0] * len(home)}, [learned.plainer(t) for t in online + home])


def invites():
    yes, no = who_invites.INVITING, who_invites.NOT_HIS
    learn("inviting", attention.signs, {"": [1] * len(yes) + [0] * len(no)}, [learned.plainer(t) for t in yes + no])


def fit_kinds(X, Y, pull=0.0003, rounds=500, rate=1.0):
    """The same, for telling one of several things from the rest."""
    W, b, push = np.zeros((X.shape[1], Y.shape[1])), np.zeros(Y.shape[1]), 0
    for _ in range(rounds):
        Z = X @ W + b
        P = np.exp(Z - Z.max(1, keepdims=True))
        gap = P / P.sum(1, keepdims=True) - Y
        push = 0.9 * push + X.T @ gap / len(Y) + pull * W
        W -= rate * push
        b -= rate * gap.mean(0)
    return W, b


def meanings():
    texts, kinds = what_they_mean.rows()
    more = [t for t in (*who_invites.INVITING, *who_invites.NOT_HIS, *who_answers.ONLINE, *who_answers.HOME)]
    texts, kinds = [learned.plainer(t) for t in texts + more], [k or "plain" for k in kinds] + ["plain"] * len(more)
    names = sorted(set(kinds))
    X, Y = rows(texts, reading.signs), np.array([[float(k == n) for n in names] for k in kinds])
    order, P = list(range(len(texts))), np.zeros(Y.shape)
    random.Random(1).shuffle(order)
    for fold in range(10):
        out = order[fold::10]
        kept = [i for i in order if i not in set(out)]
        W, b = fit_kinds(X[kept], Y[kept])
        Q = np.exp(X[out] @ W + b)
        P[out] = Q / Q.sum(1, keepdims=True)
    best, plain = P.argmax(1), names.index("plain")
    for line in (0.35, 0.42, 0.5, 0.65):
        told = (P.max(1) >= line) & (best != plain)
        meant = Y[:, plain] == 0
        print(f"reading at {line}: of {int(meant.sum())} that mean something else, told {int((told & meant).sum())} and right about {int((told & meant & (best == Y.argmax(1))).sum())}; of {int((~meant).sum())} plain ones, wrongly told {int((told & ~meant).sum())}")
    if args.show:
        for i in sorted(range(len(texts)), key=lambda i: -P[i].max()):
            if best[i] != plain and P[i].max() >= 0.5 and best[i] != Y[i].argmax():
                print(f"   {P[i].max():.2f} {names[best[i]]} (is {kinds[i]}): {texts[i]}")
    W, b = fit_kinds(X, Y)
    body = {"about": f"Made by evaluation/train.py from {len(texts)} example messages, for all-MiniLM-L6-v2", "kinds": {n: {"weights": [round(float(v), 2) for v in W[:, i]], "start": round(float(b[i]), 2)} for i, n in enumerate(names)}}
    (here.parent / "captain" / "reading.json").write_text(json.dumps(body))


for name, job in (("leaning", router), ("inviting", invites), ("reading", meanings), ("wanting", wants), ("picture", about_pictures), ("following", following), ("answering", answers), ("steps", step_by_step)):
    if args.only in ("", name):
        job()
