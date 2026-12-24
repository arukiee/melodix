"""Next-attempt key accuracy on OSF x42sz. See RELEASE_CHECKLIST.md."""
import csv
from collections import defaultdict
from pathlib import Path
import sys

import torch
from sklearn.model_selection import GroupKFold

from app.tests.benchmarks.beginner_piano import predict, report, tensors
from app.tests.benchmarks.unseen_phrases import exercises


def history(attempts):
    # Use only signals common to both studies. Reset at each new melody.
    rows = []
    for i, ((correct, count_error), (following, _)) in enumerate(zip(attempts, attempts[1:]), 1):
        past = sum(not hit for hit, _ in attempts[:i]) / i
        rows.append(([correct, count_error, past, i], following))
    return rows


def read_learning(path):
    trials = defaultdict(dict)
    with path.open() as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            if row["Musician"] != "No" or row["block"] != "1" or row["Trial"] == "0":
                continue
            key = (row["subID"], int(row["trialID"]), int(row["Trial"]))
            position = int(row["key_num"])
            if position in trials[key]:
                raise ValueError("Duplicate key position")
            trials[key][position] = (int(row["TrialErr"]), int(row["Kerr"]))
    sequences = {}
    for student, tune in sorted({(s, t) for s, t, _ in trials}):
        attempts = []
        for i in range(1, 5):
            keys = trials[student, tune, i]
            counts = {c for c, _ in keys.values()}
            if set(keys) != {0, 1, 2, 3} or len(counts) != 1 or not counts <= {0, 1}:
                raise ValueError("Incomplete or inconsistent trial")
            wrong = any(error for _, error in keys.values())
            attempts.append((int(not (wrong or 1 in counts)), counts.pop()))
        sequences[student, tune] = history(attempts)
    return sequences


def splits(keys):
    # Four successive IDs per stimulus sheet page share a finger pattern.
    students = [s for s, _ in keys]
    for page in range(4):
        for train, test in GroupKFold(6).split(keys, groups=students):
            fit = [i for i in train if keys[i][1] // 4 != page]
            held = [i for i in test if keys[i][1] // 4 == page]
            yield fit, held


def evaluate(root):
    target = read_learning(root / "behav_dat.txt")
    assert len(target) == 26*16
    x, y = tensors(target)
    source = {}
    for key, seq in exercises(root).items():
        attempts = [(f[0], int(f[2] != 0)) for f, _, _ in seq]
        source[key] = history(attempts + [(seq[-1][1], None)])
    old_x, old_y = tensors(source)
    report("Caramiaux to OSF", [predict(old_x, old_y, x, y)], 26)
    rows, combined, seen = [], [], []
    for train, test in splits(list(target)):
        rows.append(predict(x[train], y[train], x[test], y[test]))
        combined.append(predict(torch.cat((old_x, x[train])), torch.cat((old_y, y[train])),
                                x[test], y[test]))
        seen.extend(test)
    assert sorted(seen) == list(range(len(target)))
    report("OSF crossed", rows, 26)
    report("Combined crossed", combined, 26)


if __name__ == "__main__":
    torch.set_num_threads(1)
    evaluate(Path(sys.argv[1]))
