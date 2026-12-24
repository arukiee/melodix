import csv

import pytest

np = pytest.importorskip("numpy")
sf = pytest.importorskip("soundfile")
pytest.importorskip("torch")
pytest.importorskip("sklearn")

from app.tests.benchmarks.beginner_piano import REFERENCE, decode, trial, replication


def test_midi_control_levels_and_extra_key(tmp_path):
    path = tmp_path / "trial.wav"
    sf.write(path, np.repeat(np.array([0, *REFERENCE, 0])/120, 4800), 48000)
    keys, times = decode(path)
    assert keys == REFERENCE
    hits, features = trial(keys, times)
    assert hits == [1]*8
    assert features == pytest.approx([1, 1, 0, .1, 0])
    hits, features = trial((*keys, 72), np.arange(9)/4)
    assert hits == [1]*8 and features[0] == 0
    hits, _ = trial(keys[:2]+(53,)+keys[3:], times)
    assert hits == [1, 1, 0, 1, 1, 1, 1, 1]


def test_retry_never_uses_second_score_as_input(tmp_path):
    path = tmp_path / "test.csv"
    with path.open("w") as out:
        writer = csv.writer(out)
        writer.writerow("pid block tune kbip sessitem scoretype score".split())
        for block in (1, 2, 3):
            for measure in range(1, 9):
                writer.writerow(["p", block, "A", "K", 2, measure, .5])
            if block != 3:
                writer.writerow(["p", block, "A", "K", 3, 7, .7 if block == 1 else .4])
    a, b = replication(path)["p"]
    assert a[0][:5] == b[0][:5] == [.5]*5
    assert (a[1], b[1]) == (1, 0)


def test_transfer_exercises_have_distinct_expected_orders():
    from app.tests.benchmarks.unseen_phrases import EXERCISES

    for phase, notes in EXERCISES.items():
        for test, reference in EXERCISES.items():
            _, features = trial(notes, np.arange(8) / 4, reference)
            assert features[0] == int(phase == test)


def test_crossed_splits_exclude_every_test_student_and_exercise():
    from app.tests.benchmarks.unseen_phrases import crossed_splits

    rows = {(s, p): [([1], 1, p)] for s in range(12) for p in range(3)}
    keys = list(rows)
    seen = []
    for train, test, excluded in crossed_splits(rows):
        fit = {keys[i] for i in train if keys[i][1] not in excluded}
        for i in test:
            student, exercise = keys[i]
            if exercise in excluded:
                assert all(s != student and p != exercise for s, p in fit)
                seen.append(keys[i])
    assert sorted(seen) == sorted(keys)


def test_independent_split_holds_out_whole_patterns_and_people():
    from app.tests.benchmarks.independent_piano import splits

    keys = [(s, t) for s in range(26) for t in range(16)]
    seen = []
    for train, test in splits(keys):
        assert {keys[i][0] for i in train}.isdisjoint(keys[i][0] for i in test)
        assert {keys[i][1] // 4 for i in train}.isdisjoint(keys[i][1] // 4 for i in test)
        seen.extend(test)
    assert sorted(seen) == list(range(len(keys)))


def test_independent_key_errors_and_count_errors(tmp_path):
    from app.tests.benchmarks.independent_piano import read_learning

    path = tmp_path / "behav_dat.txt"
    with path.open("w") as out:
        writer = csv.writer(out, delimiter="\t")
        writer.writerow("subID trialID block Trial key_num TrialErr Kerr Musician".split())
        for i in reversed(range(5)):
            for k in range(4):
                writer.writerow(["a", 0, 1, i, k, int(i == 3), int(i == 2 and k == 1), "No"])
    rows = read_learning(path)["a", 0]
    assert [label for _, label in rows] == [0, 0, 1]
    assert rows[0][0] == [1, 0, 0., 1]
    assert rows[2][0] == [0, 1, 2/3, 3]
