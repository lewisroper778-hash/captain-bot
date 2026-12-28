"""Works out the numbers in captain/leaning.json: a straight line through what messages mean, with the ones worth asking the online model about on one side of it.

    python evaluation/train_router.py --meaning /opt/meaning

Uses the examples in who_answers.py and tests/everyday.py, and the first three unseen sets, which had already done their job. Later ones are never used."""
import argparse
import json
import pathlib
import random
import sys

import numpy as np

here = pathlib.Path(__file__).parent
sys.path[:0] = [str(here), str(here.parent)]
import who_answers                                                  # noqa: E402

from captain import routing                                         # noqa: E402
from captain.meaning import Reader                                  # noqa: E402
from tests import everyday                                          # noqa: E402

args = argparse.ArgumentParser()
args.add_argument("--meaning", default="/opt/meaning")
args = args.parse_args()

online, home = [*who_answers.ONLINE, *everyday.HARD], [*who_answers.HOME, *everyday.EVERYDAY]
for name in ("unseen_1", "unseen_2", "unseen_3"):
    for scene in json.load(open(here / f"{name}.json"))["scenes"]:
        if where := scene.get("auto", {}).get("route"):
            (online if where == "online" else home).append(scene["chat"][-1][1])
texts = [routing.plainer(t) for t in online + home]
reader = Reader(pathlib.Path(args.meaning))
X = np.array(reader.read(texts))
X /= np.linalg.norm(X, axis=1, keepdims=True)
X = np.hstack([X, [routing.signs(t) for t in texts]])
y = np.array([1.0] * len(online) + [0.0] * len(home))


def fit(X, y, pull=0.0003, rounds=4000, rate=1.0):
    """Logistic regression. `pull` keeps the numbers small, so that no one example counts for much."""
    w, b = np.zeros(X.shape[1]), 0.0
    share = np.where(y == 1, 0.5 / y.mean(), 0.5 / (1 - y.mean()))
    for _ in range(rounds):
        gap = share * (1 / (1 + np.exp(-(X @ w + b))) - y)
        w -= rate * (X.T @ gap / len(y) + pull * w)
        b -= rate * gap.mean()
    return w, b


order = list(range(len(y)))
random.Random(1).shuffle(order)
right = np.zeros(len(y))
for fold in range(10):                                              # each tenth is judged by numbers worked out from the other nine
    out = order[fold::10]
    kept = [i for i in order if i not in set(out)]
    w, b = fit(X[kept], y[kept])
    right[out] = 1 / (1 + np.exp(-(X[out] @ w + b)))
for line in (0.5, 0.6, 0.7, 0.8):
    print(f"at {line}: {int((right[y == 1] >= line).sum())} of {int(y.sum())} technical ones found, {int((right[y == 0] >= line).sum())} of {int((1 - y).sum())} everyday ones wrongly sent online")
for score, text in sorted(((s, t) for s, t, was in zip(right, texts, y) if not was and s >= routing.LEAN), reverse=True):
    print(f"   {score:.2f} {text}")
w, b = fit(X, y)
json.dump({"about": f"Made by evaluation/train_router.py from {len(y)} example messages, for all-MiniLM-L6-v2", "weights": [round(float(v), 3) for v in w], "start": round(float(b), 3)}, open(here.parent / "captain" / "leaning.json", "w"))
print("wrote captain/leaning.json,", len(w), "numbers")
