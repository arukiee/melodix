from app.services.exercise_mastery import skill_key_for


def test_ear_identify_skill_key():
    assert skill_key_for("ear_identify", {"correct_note": "C4", "options": ["C4", "D4"]}) == "ear_identify:C4_vs_D4"
