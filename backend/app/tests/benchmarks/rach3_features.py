"""Offline Rach3 feature comparison. All performance inputs precede the target attack."""
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from math import log2
from pathlib import Path
import sys

from app.tests.benchmarks.rach3 import attacks, contexts, matched_windows, recordings, score_groups


def score_index(timed):
    times, groups = zip(*timed)
    chords = [tuple(p for p, _ in g) for g in groups]
    rhythm = {}
    for i in range(3, len(groups)):
        # Never disambiguate the written rhythm using later performance data.
        key = tuple(chords[i-3:i+1])
        gaps = tuple(round(times[j]-times[j-1], 6) for j in range(i-2, i+1))
        if min(gaps) <= 0 or (key in rhythm and rhythm[key] != gaps):
            rhythm[key] = None
        else:
            rhythm[key] = gaps
    return contexts(groups), rhythm


def musical_features(previous, pitch, gaps):
    elapsed = previous[-1][0] - previous[0][0]
    leap = pitch - min(previous[-1][1], key=lambda k: abs(k-pitch))
    rate = log2(0.5 / elapsed)  # two previous attack intervals relative to 4 attacks/s
    if not gaps:
        return rate, 0., 0., 0., leap / 12, abs(leap) / 12
    bpm = 60 * sum(gaps[:2]) / elapsed
    complexity = log2(max(gaps) / min(gaps))
    return rate, log2(bpm / 120), complexity, 1., leap / 12, abs(leap) / 12


def collect_features(root, streams):
    @lru_cache(maxsize=8)
    def index(piece):
        return score_index(list(score_groups(root / 'scores' / (piece + '.musicxml'), timed=True)))

    learners = defaultdict(lambda: defaultdict(list))
    for path, events in streams:
        player, piece = path.stem[:2], path.stem[11:23]
        lookup, rhythm = index(piece)
        for window, target in matched_windows(events, lookup):
            key = tuple(tuple(k) for _, k in window[:3]) + (tuple(p for p, _ in target),)
            for pitch, staff in target:
                if staff in ('1', '2'):
                    features = musical_features(window[:3], pitch, rhythm[key])
                    learners[player][piece, staff, pitch].append((int(pitch in window[3][1]), *features))
    return learners


def feature_batch(skills):
    import torch
    sequences = []
    labels = []
    for rows in skills.values():
        for start in range(0, len(rows)-1, 20):
            chunk = rows[start:start+20]
            errors = []
            sequence = []
            for previous, target in zip(chunk, chunk[1:]):
                errors.append(1 - previous[0])
                recent = errors[-5:]
                sequence.append((*target[1:], errors[-1], sum(recent)/len(recent),
                                 sum(errors)/len(errors)))
            sequences.append(sequence + [(0.,)*9] * (19-len(sequence)))
            labels.append([row[0] for row in chunk[1:]] + [-1.] * (19-len(sequence)))
    return torch.tensor(sequences, dtype=torch.float32), torch.tensor(labels, dtype=torch.float32)


if __name__ == "__main__":
    from app.tests.benchmarks.rach3_calibration import compare, predict_splits

    root = Path(sys.argv[1])
    paths = recordings(root)
    with ProcessPoolExecutor(4) as pool:
        learners = collect_features(root, zip(paths, pool.map(attacks, paths)))
    compare(predict_splits(learners, feature_batch))
