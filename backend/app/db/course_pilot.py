"""Unit 1 preview. Keep it out of the shared curriculum tables and public path catalogue."""

from uuid import NAMESPACE_URL, uuid5

from app.models.curriculum import (
    CurriculumExercise, CurriculumLesson, CurriculumModule, CurriculumUnit, LearningPath,
)

PILOT_SLUG = "s1-pilot-v1-u1"
PILOT_ID = uuid5(NAMESPACE_URL, f"melodix/course/{PILOT_SLUG}")
PILOT_HREF = f"/course/lessons/{PILOT_SLUG}"


def pilot_path() -> LearningPath:
    c, d, e = "C4", "D4", "E4"
    phrase = dict(notes=[c, d, e], beats=[1, 1, 1], tempo_bpm=60)
    falling = dict(**phrase, count_in_beats=4)
    cards = [
        dict(kind="explore", mode="explore", target_note=c, keys=[c],
             prompt="Meet middle C (C4). Find the pair of black keys. Tap the white key just to their left. Listen, then tap it again."),
        dict(kind="find_by_name", mode="guided", target_note=c, keys=[c], show_labels=True,
             prompt="Find C4. Tap the key marked C4 and listen to its sound."),
        dict(kind="explore", mode="explore", target_note=d, keys=[c, d], notes=[c, c, d, d],
             prompt="D4 sits between the two black keys. Tap C4 twice, then D4 twice. Can you hear the sound go up?"),
        dict(kind="find_by_name", mode="scored", target_note=d, keys=[c, d], show_labels=False,
             prompt="Where is D4? Tap the key, then listen."),
        dict(kind="find_by_sound", mode="scored", target_note=c, keys=[c, d], show_labels=False,
             prompt="Listen to one note. Tap the key that sounds the same. You can listen again."),
        dict(kind="explore", mode="explore", target_note=e, keys=[d, e], notes=[d, e],
             prompt="E4 is just to the right of the two black keys. Play D4, then E4. Listen for the higher sound."),
        dict(kind="find_by_name", mode="scored", target_note=e, keys=[c, d, e], show_labels=False,
             prompt="Find E4 on the keyboard. Tap it to hear it again."),
        dict(kind="name_by_sound", mode="scored", target_note=d, options=[c, d, e],
             prompt="Listen again if you need to. Which note did you hear? Choose C4, D4 or E4."),
        dict(kind="pattern", mode="scored", cue="shown", **phrase,
             prompt="Play C4, D4, E4 in that order. Take your time."),
        dict(kind="pattern", mode="scored", cue="heard", **phrase,
             prompt="Listen to three notes. Play them back in order at your own pace."),
        dict(kind="falling_phrase", mode="guided", **falling,
             prompt="Count along with four beats. Press each key as its block reaches the line. Let go when the block fills."),
        dict(kind="falling_phrase", mode="scored", **falling,
             prompt="Play the same three notes after the count-in. Hold each key for one beat."),
    ]
    exercises = [
        CurriculumExercise(id=uuid5(PILOT_ID, f"card-{index}"), display_order=index,
                           title=card["prompt"], exercise_type=card["kind"], tempo_bpm=60, key_signature="C",
                           content={"version": 1, "concept": card})
        for index, card in enumerate(cards, start=1)
    ]
    lesson = CurriculumLesson(
        id=PILOT_ID, slug=PILOT_SLUG, lesson_type="preview", title="Meet C4, D4 and E4",
        learning_goal="Find three keys by name and sound, then play a short pattern.",
        display_order=1, estimated_time=4, difficulty="beginner", required_skills=[], skills_taught=[],
        prerequisites=[], xp_reward=0, ai_coaching_enabled=False, teacher_assignable=False, exercises=exercises,
    )
    unit = CurriculumUnit(id=uuid5(PILOT_ID, "unit"), slug=PILOT_SLUG, display_order=1,
                          title="Unit 1 · Three keys, three sounds", lessons=[lesson])
    module = CurriculumModule(id=uuid5(PILOT_ID, "module"), slug="s1-pilot-v1", display_order=1,
                              title="Section 1", is_unlocked_by_default=True, units=[unit])
    return LearningPath(id=uuid5(PILOT_ID, "path"), slug="course-pilot-v1", display_order=1,
                        title="Unit 1 preview", target_role="STUDENT", is_published=False, modules=[module])
