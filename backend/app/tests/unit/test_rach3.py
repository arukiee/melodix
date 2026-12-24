import pytest

pytest.importorskip("mido")
from app.tests.benchmarks.rach3 import contexts, histories, outcomes, score_groups


def test_target_is_hidden_and_ambiguous_context_is_skipped():
    groups = [((n, "1"),) for n in range(60, 67)]
    groups[3] = ((51, "2"), (63, "1"))
    events = [(i / 4, [60+i]) for i in range(7)]
    assert list(outcomes(events, contexts(groups))) == [("2", 51, 0), ("1", 63, 1)]
    other = groups[:3] + [((62, "1"),)] + groups[4:]
    assert not list(outcomes(events, contexts(groups + other)))
    events[-1] = (5, [66])
    assert not list(outcomes(events, contexts(groups)))


def test_score_keeps_chords_and_skips_tied_continuations(tmp_path):
    path = tmp_path / "score.musicxml"
    path.write_text("""<score-partwise><part><measure>
    <note><pitch><step>C</step><octave>4</octave></pitch><duration>1</duration><staff>1</staff></note>
    <note><chord/><pitch><step>E</step><alter>-1</alter><octave>4</octave></pitch><staff>1</staff></note>
    <note><pitch><step>C</step><octave>4</octave></pitch><tie type="stop"/><staff>1</staff></note>
    <backup><duration>1</duration></backup>
    <note><pitch><step>C</step><octave>3</octave></pitch><staff>2</staff></note>
    </measure></part></score-partwise>""")
    assert list(score_groups(path)) == [((48, "2"), (60, "1"), (63, "1"))]


def test_no_cross_piece_history_or_invented_hold():
    skills = {("a", "1", 60): [1, 0], ("b", "1", 60): [0, 1]}
    first, second = histories(skills)
    assert [n["played"] for n in first[0]["notes"]] == ["C4", None]
    assert [n["played"] for n in second[0]["notes"]] == [None, "C4"]
    assert all("held" not in n for n in first[0]["notes"])


def test_nested_scores_exclude_test_and_validation_pianists():
    pytest.importorskip("sklearn")
    from app.tests.benchmarks.rach3_calibration import split_predictions

    players = ("a", "b", "c", "d")
    predictions = {(("a", "b"), "c"): [[3]], (("b", "c"), "a"): [[1]],
                   (("a", "c"), "b"): [[2]], (("a", "b", "c"), "d"): [[4]]}
    import numpy as np
    predictions = {k: np.array(v) for k, v in predictions.items()}
    val, held = split_predictions(predictions, players, "d")
    assert val.ravel().tolist() == [1, 2, 3]
    assert held.ravel().tolist() == [4]


def test_validation_threshold_respects_false_alarm_budget_and_ties():
    pytest.importorskip("sklearn")
    import numpy as np
    from app.tests.benchmarks.rach3_calibration import threshold

    y = np.array([1, 1, 0, 1, 0])
    risk = np.array([.9, .8, .8, .7, .1])
    assert threshold(y, risk, 1) == .7
    assert threshold(y, risk, .002) == .9
    assert np.isinf(threshold(y[1:], risk[1:], .002))


def test_tempo_uses_previous_attacks_and_interval_uses_nearest_chord_tone():
    from app.tests.benchmarks.rach3_features import musical_features

    previous = [(0, [62]), (.25, [63]), (.5, [48, 64])]
    # Two half-beat gaps at 120 BPM, then a written whole beat into the target.
    assert musical_features(previous, 67, (.5, .5, 1)) == (0, 0, 1, 1, .25, .25)
    assert musical_features(previous, 61, None) == (0, 0, 0, 0, -.25, .25)


def test_ambiguous_written_rhythm_is_unavailable():
    from app.tests.benchmarks.rach3_features import score_index

    groups = [(t, ((60+i%4, "1"),)) for i, t in enumerate([0, 1, 2, 3, 4, 5, 6, 8])]
    _, rhythm = score_index(groups)
    assert rhythm[((60,), (61,), (62,), (63,))] is None


def test_features_do_not_see_current_pitch_result_or_another_piece():
    torch = pytest.importorskip("torch")
    from app.tests.benchmarks.rach3_features import feature_batch

    hit = (1, 0., 0., 1., 1., .25, .25)
    miss = (0, *hit[1:])
    def encode(second):
        return feature_batch({("a", "1", 60): [hit, second, hit], ("b", "1", 60): [miss, hit]})
    x, y = encode(miss)
    other, _ = encode(hit)
    torch.testing.assert_close(x[:, 0], other[:, 0])
    assert x[0, 1, -3:].tolist() == [1., .5, .5]
    assert x[1, 0, -3:].tolist() == [1., 1., 1.]
    assert y[:, :3].tolist() == [[0, 1, -1], [1, -1, -1]]
