"""Local noncommercial Rach3 study. See RELEASE_CHECKLIST.md for data and assumptions."""
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import sys
from xml.etree import ElementTree

import mido


def recordings(root):
    return [path for path in sorted((root / "rehearsals").glob("p*/*.mid"))
            if (root / "scores" / (path.stem[11:23] + ".musicxml")).is_file()]


def attacks(path):
    groups = []
    time = 0.
    for message in mido.MidiFile(path):
        time += message.time
        if message.type == "note_on" and message.velocity:
            if not groups or time - groups[-1][0] > .04:
                groups.append((time, []))
            groups[-1][1].append(message.note)
    return [(round(t, 4), sorted(keys)) for t, keys in groups]


def score_groups(path, timed=False):
    # Rach3 scores have one part. Staff is a proxy for hand, not measured fingering.
    part, = ElementTree.parse(path).findall("part")
    divisions = 1
    origin = 0.
    for measure in part.findall("measure"):
        divisions = int(measure.findtext("attributes/divisions", divisions))
        groups = defaultdict(list)
        cursor = onset = length = 0
        for item in measure:
            duration = int(item.findtext("duration", "0"))
            if item.tag == "backup":
                cursor -= duration
            elif item.tag == "forward":
                cursor += duration
                length = max(length, cursor)
            elif item.tag == "note" and item.find("grace") is None:
                if item.find("chord") is None:
                    onset = cursor
                    cursor += duration
                    length = max(length, cursor)
                pitch = item.find("pitch")
                if pitch is None or item.find("tie[@type='stop']") is not None:
                    continue
                midi = (int(pitch.findtext("octave")) + 1) * 12
                midi += "C D EF G A B".index(pitch.findtext("step")) + int(pitch.findtext("alter", "0"))
                groups[onset].append((midi, item.findtext("staff")))
        for tick in sorted(groups):
            chord = tuple(sorted(groups[tick]))
            yield (origin + tick / divisions, chord) if timed else chord
        origin += length / divisions


def contexts(groups):
    # Never use the evaluated attack to choose its expected pitches.
    chords = [tuple(p for p, _ in group) for group in groups]
    lookup = {}
    for i in range(3, len(groups) - 3):
        key = tuple(chords[i-3:i] + chords[i+1:i+4])
        target = groups[i]
        if key in lookup and lookup[key] != target:
            lookup[key] = None
        else:
            lookup[key] = target
    return lookup


def matched_windows(events, lookup):
    # Disjoint windows prevent a prediction target serving as another's exact anchor.
    for start in range(0, len(events)-6, 7):
        window = events[start:start+7]
        if any(b[0] - a[0] > 1.5 for a, b in zip(window, window[1:])):
            continue
        key = tuple(tuple(keys) for _, keys in window[:3] + window[4:])
        target = lookup.get(key)
        if not target or len({p for p, _ in target}) != len(target):
            continue
        yield window, target


def outcomes(events, lookup):
    for window, target in matched_windows(events, lookup):
        for pitch, staff in target:
            if staff in ("1", "2"):
                yield staff, pitch, int(pitch in window[3][1])


def collect(root, streams):
    from functools import lru_cache

    @lru_cache(maxsize=8)
    def index(piece):
        return contexts(list(score_groups(root / "scores" / (piece + ".musicxml"))))

    learners = defaultdict(lambda: defaultdict(list))
    totals = defaultdict(lambda: [0, 0, 0])
    for path, events in streams:
        player, piece = path.stem[:2], path.stem[11:23]
        counts = totals[player]
        counts[0] += 1
        counts[1] += len(events)
        rows = list(outcomes(events, index(piece)))
        counts[2] += bool(rows)
        for staff, pitch, hit in rows:
            learners[player][piece, staff, pitch].append(hit)
    for player, skills in learners.items():
        print(player, "files, attacks, contributing files", totals[player], "labels",
              sum(map(len, skills.values())), "errors", sum(v.count(0) for v in skills.values()), flush=True)
    return learners


def histories(skills):
    # Only pitch has a reference here. Leave timing and release evidence absent.
    for (_, staff, pitch), hits in skills.items():
        name = "C C# D D# E F F# G G# A A# B".split()[pitch % 12] + str(pitch // 12 - 1)
        for start in range(0, len(hits) - 1, 20):
            yield [{"notes": [dict(event_id=i+1, hand="right" if staff == "1" else "left",
                                   note=name, played=name if hit else None, tags=[])
                              for i, hit in enumerate(hits[start:start+20])]}]


def evaluate(learners):
    import torch
    from sklearn.metrics import average_precision_score, roc_auc_score
    from app.tests.benchmarks.knowledge_tracing import batch, train, logistic_baseline, running_means

    def report(name, truth, predictions):
        print(name, "n", len(truth), "pitch absent", int((1-truth).sum()), flush=True)
        for method, prob in predictions.items():
            assert prob.shape == truth.shape and torch.isfinite(prob).all()
            flagged = prob < .5
            print(method, "errors flagged", int((flagged & (truth == 0)).sum()),
                  "false alarms", int((flagged & (truth == 1)).sum()), flush=True)
            print(method, "accuracy %.3f%% Brier %.6f error AUROC %.4f error AP %.4f" % (
                100*((prob >= .5) == truth).float().mean(), (prob-truth).square().mean(),
                roc_auc_score(1-truth, 1-prob), average_precision_score(1-truth, 1-prob)), flush=True)

    torch.set_num_threads(1)
    folds = []
    assert set(learners) == {"p1", "p2", "p3", "p4"}
    for test in sorted(learners):
        training = [h for player in sorted(learners) if player != test for h in histories(learners[player])]
        features, labels = batch(histories(learners[test]))
        valid = labels >= 0
        probs = {}
        for objective in ("bce", "weighted", "focal"):
            torch.manual_seed(42)
            model = train(training, objective)
            with torch.no_grad():
                probs["LSTM " + objective] = model(features).sigmoid()[valid]
            print(test, objective, "trained", flush=True)
        logistic = logistic_baseline(training)
        with torch.no_grad():
            probs["Logistic"] = logistic(running_means(features)).squeeze(-1).sigmoid()[valid]
        folds.append((labels[valid], probs))
        report(test, *folds[-1])
    report("Pooled", torch.cat([y for y, _ in folds]),
           {key: torch.cat([p[key] for _, p in folds]) for key in probs})


if __name__ == "__main__":
    root = Path(sys.argv[1])
    paths = recordings(root)
    with ProcessPoolExecutor(4) as pool:
        learners = collect(root, zip(paths, pool.map(attacks, paths)))
    evaluate(learners)
