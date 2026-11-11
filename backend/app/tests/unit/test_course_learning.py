from app.services.course_learning import classify_attempt


def test_classifies_adjacent_note():
    result = classify_attempt("D4", "E4", 500, 500, 0)
    assert result.is_correct is False
    assert result.error_type == "adjacent_key"


def test_classifies_octave_error():
    result = classify_attempt("D4", "D5", 500, 500, 0)
    assert result.error_type == "octave_error"


def test_classifies_slow_correct_and_hint_dependency():
    assert classify_attempt("D4", "D4", 1001, 500, 0).error_type == "slow_correct"
    assert classify_attempt("D4", "D4", 500, 500, 1).error_type == "hint_dependent"
