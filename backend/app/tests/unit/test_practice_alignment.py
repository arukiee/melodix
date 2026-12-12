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
