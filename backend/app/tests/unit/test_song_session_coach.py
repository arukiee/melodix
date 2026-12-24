from types import SimpleNamespace as Row

from app.services.ai_coach.coaching_service import song_feedback, song_session_facts


def row(i, result="correct", expected=62, played=62, offset=0):
    return Row(transcription_note_id=i, result_type=result, expected_pitch=expected, played_pitch=played,
               timing_offset_ms=offset)


def test_review_names_speeding_up_worst_bar_and_wrong_key():
    rows = [row(i, offset=-30 * i) for i in range(12)]
    rows += [row(20, "wrong_pitch", 62, 64), row(21, "wrong_pitch", 62, 64), row(22, "missed", played=None)]
    starts = {i: float(i) for i in range(23)}
    bars = {20: 6, 21: 6, 22: 2}
    facts = song_session_facts(rows, starts, bars)
    assert facts["accuracy"] == 80 and facts["drift_ms"] <= -200
    text = song_feedback(facts)
    assert text.startswith("You played 12 of 15 notes right (80%).")
    assert "sped up" in text
    assert "You played E4 where the song needs D4 2 times." in text
    assert "Bar 6 had the most mistakes (2)." in text


def test_review_without_notes_or_mistakes():
    assert "nothing to review" in song_feedback(song_session_facts([]))
    text = song_feedback(song_session_facts([row(i) for i in range(10)]))
    assert text == "You played 10 of 10 notes right (100%). Great run. Try it at full speed or move to the next stage."


def test_one_delayed_note_does_not_imply_a_tempo_change():
    rows = [row(i) for i in range(8)] + [row(8, "late", offset=920)]
    facts = song_session_facts(rows, {i: i for i in range(9)})
    assert facts["drift_ms"] == 0
    assert "slowed down" not in song_feedback(facts)
