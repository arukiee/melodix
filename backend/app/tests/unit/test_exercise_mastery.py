from types import SimpleNamespace

from app.services.exercise_mastery import accuracy_for, recommended_reviews, skill_key_for


def test_accuracy_and_below_seventy_percent_review_selection():
    attempts = [SimpleNamespace(correct=value) for value in [False, False, True, False, True, False, False, True, False, False]]
    assert accuracy_for(attempts) == 0.3
    assert recommended_reviews([{"skill_key": "ear_identify:C4_vs_D4", "attempts": attempts}])[0]["accuracy"] == 0.3
    assert recommended_reviews([{"skill_key": "ear_identify:C4_vs_D4", "attempts": [SimpleNamespace(correct=True)]}]) == []
    assert skill_key_for("ear_identify", {"correct_note": "C4", "options": ["C4", "D4"]}) == "ear_identify:C4_vs_D4"
