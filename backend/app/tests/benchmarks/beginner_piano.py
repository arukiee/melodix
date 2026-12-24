"""Local research comparison on Caramiaux et al. and Chmiel et al. See RELEASE_CHECKLIST.md."""
from collections import defaultdict
import csv
from pathlib import Path
import sys

import numpy as np
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.model_selection import GroupKFold
import soundfile as sf
import torch
from torch.nn.utils.rnn import pad_sequence

from app.services.music_engine.note_alignment import align_notes
from app.tests.benchmarks.knowledge_tracing import fit_logistic, fit_lstm

# Sequence 1, Fig 1 (the second and third keys are inverted).
REFERENCE = (48, 55, 52, 59, 62, 65, 71, 77)


def decode(path):
    signal, rate = sf.read(path)
    if signal.ndim != 1 or rate != 48000 or not np.isfinite(signal).all():
        raise ValueError("Expected a mono 48 kHz MIDI-note control signal")
    keys = np.rint(signal * 120).astype(int)
    starts = np.flatnonzero((keys != 0) & (np.diff(keys, prepend=0) != 0))
    return tuple(keys[starts]), starts / rate


def trial(keys, times, reference=REFERENCE):
    def events(pitches):
        return [{"note": "C C# D D# E F F# G G# A A# B".split()[k % 12] + str(k//12-1)}
                for k in pitches]

    alignment = align_notes(events(keys), events(reference))
    hits = [int(a.played_index is not None and keys[a.played_index] == reference[a.reference_index])
            for a in alignment if a.reference_index is not None]
    gaps = np.diff(times)
    tempo = np.median(gaps) if len(gaps) else 0.
    variability = np.std(gaps)/np.mean(gaps) if len(gaps) else 0.
    return hits, [int(keys == reference), np.mean(hits), (len(keys)-len(reference))/len(reference), tempo, variability]


def practice(root):
    phrases, pitches = {}, {}
    for player in range(1, 49):
        runs = [trial(*decode(root / f"p{player}-{t}.wav")) for t in range(1, 9)]
        phrases[player] = [(features, following[0]) for (_, features), (_, following) in zip(runs, runs[1:])]
        for i, pitch in enumerate(REFERENCE):
            leap = (pitch-REFERENCE[i-1])/12 if i else 0.
            seq = []
            past = []
            for (hits, features), (following, _) in zip(runs, runs[1:]):
                past.append(hits[i])
                seq.append(([hits[i], np.mean(past), leap, i/7, *features], following[i]))
            pitches[player, i] = seq
    return phrases, pitches


def replication(path, with_tunes=False):
    attempts = defaultdict(dict)
    with path.open() as stream:
        for r in csv.DictReader(stream):
            if r["sessitem"] in ("2", "3"):
                key = (r["pid"], int(r["block"]), r["tune"], r["kbip"])
                attempts[key][int(r["sessitem"]), int(r["scoretype"])] = float(r["score"])
    learners = defaultdict(list)
    for (player, block, tune, device), scores in sorted(attempts.items()):
        if (2, 7) not in scores or (3, 7) not in scores:
            continue
        # Only first-attempt pitch, coverage, pitch + timing and length-adjusted scores.
        inputs = [scores[2, i] for i in (1, 2, 3, 7, 8)] + [int(device == "K"), block/4]
        row = (inputs, int(scores[3, 7] > scores[2, 7]))
        learners[player].append((*row, tune) if with_tunes else row)
    return learners


def tensors(sequences):
    x = pad_sequence([torch.tensor([f for f, _ in seq], dtype=torch.float32)
                      for seq in sequences.values()], batch_first=True)
    y = pad_sequence([torch.tensor([v for _, v in seq], dtype=torch.float32)
                      for seq in sequences.values()], batch_first=True, padding_value=-1.)
    if not torch.isfinite(x).all():
        raise ValueError("Nonfinite features")
    return x, y


def evaluate(name, sequences):
    groups = [k[0] if isinstance(k, tuple) else k for k in sequences]
    x, y = tensors(sequences)
    rows = []
    for train, test in GroupKFold(6).split(x, groups=groups):
        assert set(np.array(groups)[train]).isdisjoint(np.array(groups)[test])
        rows.append(predict(x[train], y[train], x[test], y[test]))
    report(name, rows, len(set(groups)))


def predict(x, y, test_x, test_y):
    values = x[y >= 0]
    mean, std = values.mean(0), values.std(0).clamp_min(.0001)
    inputs, test = (x-mean)/std, (test_x-mean)/std
    valid = test_y >= 0
    labels = test_y[valid]
    torch.manual_seed(42)
    lr = fit_logistic(inputs, y)
    with torch.no_grad():
        outputs = [labels, torch.full_like(labels, y[y >= 0].mean()),
                   lr(test).squeeze(-1).sigmoid()[valid]]
    for loss in ("bce", "weighted"):
        preds = []
        for seed in (42, 43, 44):
            torch.manual_seed(seed)
            model = fit_lstm(inputs, y, loss)
            with torch.no_grad():
                preds.append(model(test).sigmoid()[valid])
        outputs.append(torch.stack(preds).mean(0))
    return torch.stack(outputs, 1)


def report(name, rows, players):
    # Report risk of a pitch miss, imperfect phrase or non-improvement.
    results = 1-torch.cat(rows).numpy()
    target = results[:, 0]
    print(name, players, len(target), int(target.sum()))
    for label, risk in zip(("Prevalence", "Logistic", "LSTM", "Weighted"), results[:, 1:].T):
        tp = int(target[risk > .5].sum())
        fp = int((risk > .5).sum()) - tp
        print(label, "AUC %.4f AP %.4f Brier %.5f TP %d FP %d" % (
            roc_auc_score(target, risk), average_precision_score(target, risk),
            brier_score_loss(target, risk), tp, fp))


if __name__ == "__main__":
    torch.set_num_threads(1)
    root = Path(sys.argv[1])
    evaluate("Retry without improvement", replication(root / "replicreslong_di.csv"))
    phrases, pitches = practice(root)
    evaluate("Imperfect phrase", phrases)
    evaluate("Pitch miss", pitches)
