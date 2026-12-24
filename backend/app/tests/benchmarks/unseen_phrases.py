"""Crossed student and exercise holdouts. Run locally with the data in RELEASE_CHECKLIST.md."""
from pathlib import Path
import sys

import numpy as np
from sklearn.model_selection import GroupKFold
import torch

from app.tests.benchmarks.beginner_piano import (
    REFERENCE, decode, predict, replication, report, tensors, trial,
)

# Caramiaux et al., Fig 1, phases 02, 06 and 07.
EXERCISES = {2: REFERENCE, 6: (48, 52, 55, 59, 62, 65, 71, 77),
             7: (48, 55, 52, 59, 62, 71, 65, 77)}


def exercises(root):
    sequences = {}
    for player in range(1, 49):
        for phase, reference in EXERCISES.items():
            prefix = f"p{player}-" if phase == 2 else f"p{player}-{phase}-"
            runs = [trial(*decode(root / f"{prefix}{t}.wav"), reference)[1] for t in range(1, 5)]
            sequences[player, phase] = [(a, b[0], phase) for a, b in zip(runs, runs[1:])]
    return sequences


def crossed_splits(sequences):
    students = np.array([key[0] if isinstance(key, tuple) else key for key in sequences])
    tunes = np.array([t for seq in sequences.values() for _, _, t in seq])
    for _, held in GroupKFold(3).split(tunes, groups=tunes):
        excluded = set(tunes[held])
        for train, test in GroupKFold(6).split(students, groups=students):
            assert set(students[train]).isdisjoint(students[test])
            yield train, test, excluded


def evaluate(name, sequences):
    keys = list(sequences)
    rows = []
    by_tune = {}
    seen = set()
    for train, test, excluded in crossed_splits(sequences):
        training = {keys[i]: [(x, y) for x, y, t in sequences[keys[i]] if t not in excluded]
                    for i in train}
        training = {key: seq for key, seq in training.items() if seq}
        # The recurrent state can see earlier inputs from this learner. Score held tunes only.
        testing = {}
        tunes = []
        for i in test:
            seq = []
            for j, (x, y, tune) in enumerate(sequences[keys[i]]):
                seq.append((x, y if tune in excluded else -1))
                if tune in excluded:
                    assert (i, j) not in seen
                    seen.add((i, j))
                    tunes.append(tune)
            testing[keys[i]] = seq
        if not tunes:
            continue
        scores = predict(*tensors(training), *tensors(testing))
        assert len(scores) == len(tunes) and torch.isfinite(scores).all()
        rows.append(scores)
        for tune in excluded:
            by_tune.setdefault(tune, []).append(scores[np.array(tunes) == tune])
    assert len(seen) == sum(map(len, sequences.values()))
    report(name, rows, len({k[0] if isinstance(k, tuple) else k for k in keys}))
    if len(by_tune) == 3:
        for tune in sorted(by_tune):
            report(f"Phase {tune}", by_tune[tune], 48)


if __name__ == "__main__":
    torch.set_num_threads(1)
    root = Path(sys.argv[1])
    evaluate("Retry", replication(root / "replicreslong_di.csv", with_tunes=True))
    evaluate("Phrase", exercises(root))
