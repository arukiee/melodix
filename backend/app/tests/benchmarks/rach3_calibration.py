"""Offline nested player splits for Rach3. No application weights or student data."""
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations
from pathlib import Path
import sys

import numpy as np
from scipy.special import expit
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score

from app.tests.benchmarks.rach3 import attacks, collect, histories, recordings


def predict_splits(learners, feature_batch=None):
    import torch
    from app.tests.benchmarks.knowledge_tracing import batch, fit_lstm, fit_logistic, running_means

    torch.set_num_threads(1)
    players = sorted(learners)
    assert len(players) == 4
    batches = {p: feature_batch(learners[p]) if feature_batch else batch(histories(learners[p]))
               for p in players}

    def logistic_inputs(x):
        return x if feature_batch else running_means(x)

    predictions = {}
    for n in (2, 3):
        for group in combinations(players, n):
            inputs, labels = (torch.cat([batches[p][i] for p in group]) for i in (0, 1))
            torch.manual_seed(42)
            model = fit_lstm(inputs, labels, "weighted")
            lr = fit_logistic(logistic_inputs(inputs), labels)
            for p in players:
                if p in group:
                    continue
                x, y = batches[p]
                valid = y >= 0
                # Convert both logits to error risk, so larger means more likely absent.
                with torch.no_grad():
                    predictions[group, p] = np.column_stack((
                        1-y[valid], -model(x)[valid], -lr(logistic_inputs(x)).squeeze(-1)[valid]))
            print("Fitted", group, flush=True)
    return predictions


def threshold(y, risk, max_fpr):
    """Maximize error F1 under the validation false-positive budget. Never split ties."""
    order = np.argsort(-risk)
    scores = risk[order]
    ends = np.flatnonzero(np.r_[scores[1:] != scores[:-1], True])
    tp = np.cumsum(y[order], dtype=np.int64)[ends]
    fp = ends + 1 - tp
    valid = (fp <= max_fpr * (len(y) - y.sum())) & (tp > 0)
    if not valid.any():
        return np.inf
    f1 = 2 * tp / (ends + 1 + y.sum())
    return scores[ends[np.argmax(np.where(valid, f1, -1))]]


def split_predictions(predictions, players, test):
    train = tuple(p for p in players if p != test)
    validation = np.vstack([predictions[tuple(p for p in train if p != val), val] for val in train])
    return validation.astype(float), predictions[train, test].astype(float)


def compare(predictions):
    players = sorted({p for _, p in predictions})
    results = {}
    for test in players:
        val, held = split_predictions(predictions, players, test)
        y = held[:, 0]
        for col, name in enumerate(("weighted", "logistic"), 1):
            platt = LogisticRegression(alpha=1e-6, tol=1e-9).fit(val[:, [col]], val[:, 0])
            risk = platt.predict_proba(val[:, [col]])[:, 1]
            calibrated = platt.predict_proba(held[:, [col]])[:, 1]
            raw = expit(held[:, col])
            print(test, name, "error AUROC %.5f AP %.5f" % (
                roc_auc_score(y, calibrated), average_precision_score(y, calibrated)))
            for policy, prob, cutoff in (
                ("raw", raw, .5), ("calibrated", calibrated, .5),
                ("best-F1", calibrated, threshold(val[:, 0], risk, 1.)),
                ("low-FP", calibrated, threshold(val[:, 0], risk, .002)),
            ):
                flagged = prob >= cutoff
                tp = int(y[flagged].sum())
                fp = int(flagged.sum()) - tp
                row = np.array([tp, fp, y.sum(), len(y), ((prob-y)**2).sum(), prob.sum()])
                results[name, policy] = results.get((name, policy), 0) + row
                print(test, name, policy, f"{cutoff:.6f}", tp, fp, f"{row[4]/len(y):.6f}")
    for key, (tp, fp, pos, n, squared, total) in results.items():
        precision = tp / (tp+fp) if tp+fp else np.nan
        print(*key, int(tp), int(fp), f"precision {precision:.3%} recall {tp/pos:.3%}",
              f"F1 {2*tp/(pos+tp+fp):.3%} Brier {squared/n:.6f} mean risk {total/n:.3%}")


if __name__ == "__main__":
    root = Path(sys.argv[1])
    paths = recordings(root)
    with ProcessPoolExecutor(4) as pool:
        learners = collect(root, zip(paths, pool.map(attacks, paths)))
    compare(predict_splits(learners))
