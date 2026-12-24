from app.services.music_engine.practice_scorer import score_segment


def notes(names):
    return [{"note": name, "onset": index * 0.5, "velocity": 64} for index, name in enumerate(names)]


def test_identical_sequences_score_one_hundred_percent():
    scored = score_segment("x", notes(["C4", "D4", "E4"]), notes(["C4", "D4", "E4"]))
    assert scored.accuracy_score == 1
    assert [note["classification"] for note in scored.error_tags] == ["correct"] * 3


def test_inserted_extra_does_not_shift_following_matches():
    played = notes(["C4", "G4", "D4", "E4"])
    played[1]["onset"] = 0.25
    played[2]["onset"] = 0.5
    played[3]["onset"] = 1.0
    scored = score_segment("x", played, notes(["C4", "D4", "E4"]))
    assert [note["classification"] for note in scored.error_tags].count("extra") == 1
    assert [note["classification"] for note in scored.error_tags].count("correct") == 3
    assert scored.accuracy_score > 0.9


def test_skipped_reference_is_one_missed_note():
    played = notes(["C4", "E4"])
    played[1]["onset"] = 1.0
    scored = score_segment("x", played, notes(["C4", "D4", "E4"]))
    assert [note["classification"] for note in scored.error_tags].count("missed") == 1
    assert [note["classification"] for note in scored.error_tags].count("correct") == 2


def test_wrong_pitch_is_classified_once():
    scored = score_segment("x", notes(["C4", "F4", "E4"]), notes(["C4", "D4", "E4"]))
    assert [note["classification"] for note in scored.error_tags].count("wrong_pitch") == 1


def test_timing_tolerance_only_applies_to_aligned_pair():
    ref = notes(["C4", "D4", "E4"])
    played = notes(["C4", "D4", "E4"])
    played[0]["onset"] -= 0.2
    played[1]["onset"] += 0.02
    played[2]["onset"] += 0.2
    scored = score_segment("x", played, ref)
    assert scored.error_tags[0]["classification"] == "early"
    assert scored.error_tags[1]["classification"] == "correct"
    assert scored.error_tags[2]["classification"] == "late"


def test_empty_attempt_marks_every_reference_missed():
    scored = score_segment("x", [], notes(["C4", "D4"]))
    assert scored.accuracy_score == 0
    assert [note["classification"] for note in scored.error_tags] == ["missed", "missed"]


def test_piano_window_matches_studio_after_count_in():
    ref = notes(["E4", "E4", "F4"])
    played = notes(["E4", "E4", "F4"])
    for note, offset in zip(played, [0.058, -0.140, 0.160]):
        note["onset"] += offset
    score = score_segment("hook", played, ref)
    assert [tag["classification"] for tag in score.error_tags] == ["correct", "correct", "late"]


def test_repeated_pitch_is_matched_once_on_the_right_beat():
    ref = notes(["E4", "E4"])
    for index in range(2):
        result = score_segment("hook", [ref[index]], ref)
        assert result.error_tags[index]["classification"] == "correct"
        assert result.error_tags[1 - index]["classification"] == "missed"


def test_chord_key_order_preserves_original_press_indices():
    ref = [{"note": name, "onset": 0} for name in ("C4", "E4", "G4")]
    result = score_segment("chord", list(reversed(ref)), ref)
    assert result.accuracy_score == 1
    assert [tag["student_index"] for tag in result.error_tags] == [2, 1, 0]


def test_chord_order_across_clock_boundaries():
    ref = [{"note": name, "onset": 1} for name in ("C4", "E4", "G4")]
    played = [dict(note, onset=t) for note, t in zip(reversed(ref), [1.02, 1.04, 1.10])]
    assert score_segment("chord", played, ref).accuracy_score == 1


def test_release_is_judged_on_held_notes_only():
    from app.services.music_engine.practice_scorer import score_segment
    reference = [{"note": "C4", "onset": 0.0, "duration": 1.0}, {"note": "D4", "onset": 1.0, "duration": 1.0},
                 {"note": "E4", "onset": 2.0, "duration": 0.2}]
    played = [{"note": "C4", "onset": 0.0, "duration": 0.3}, {"note": "D4", "onset": 1.0, "duration": 2.0},
              {"note": "E4", "onset": 2.0, "duration": 0.05}]
    tags = [error["tags"] for error in score_segment("s", played, reference).error_tags]
    assert tags == [["correct", "held_short"], ["correct", "held_long"], ["correct"]]
    assert score_segment("s", played, reference).accuracy_score == 1.0
