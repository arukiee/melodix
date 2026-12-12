from datetime import datetime, timedelta, timezone
import random

from sqlalchemy.orm import Session

from app.models.user_gamification import UserGamification

QUESTS = [
    {"id": "xp", "title": "Earn 50 XP", "kind": "xp", "target": 50},
    {"id": "song", "title": "Complete 2 song lessons", "kind": "song", "target": 2},
    {"id": "stars", "title": "Earn 3 stars on songs", "kind": "stars", "target": 3},
    {"id": "lessons", "title": "Complete 3 lessons", "kind": "lesson", "target": 3},
    {"id": "drills", "title": "Complete 2 drill lessons", "kind": "drill", "target": 2},
]


def ensure_gamification(db: Session, user_id, now: datetime | None = None) -> UserGamification:
    now = now or datetime.now(timezone.utc)
    today = now.date()
    state = db.query(UserGamification).filter_by(user_id=user_id).first()
    if state is None:
        state = UserGamification(user_id=user_id, xp=0, streak_days=1, last_practice_date=today)
        db.add(state)
        db.flush()
    elif state.last_practice_date != today:
        if state.last_practice_date == today - timedelta(days=1):
            state.streak_days += 1
        else:
            state.streak_days = 1
        state.last_practice_date = today

    if state.quest_date != today:
        rng = random.Random(today.toordinal())
        state.quests = [{**quest, "progress": 0, "completed": False} for quest in rng.sample(QUESTS, 3)]
        state.quest_date = today
    return state


def stars_for_score(score: int) -> int:
    return 3 if score >= 950 else 2 if score >= 800 else 1 if score >= 600 else 0


def update_quests(state: UserGamification, events: dict[str, int]) -> None:
    quests = [dict(quest) for quest in state.quests or []]
    for quest in quests:
        quest["progress"] = min(quest["target"], quest.get("progress", 0) + events.get(quest["kind"], 0))
        quest["completed"] = quest["progress"] >= quest["target"]
    state.quests = quests
