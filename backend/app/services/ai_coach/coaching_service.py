import json
import re
from collections import Counter
import logging
from pydantic import BaseModel
from typing import List, Dict, Any

from app.services.ai_coach.ollama import generate_ollama_completion
from app.services.music_engine.base_analyzer import ScoreBreakdown, TempoMetrics, AnalysisMistake

logger = logging.getLogger("melodix.ai_coach.service")

class AICoachFeedback(BaseModel):
    summary: str
    strengths: List[str]
    improvements: List[str]
    nextGoal: str
    recommend_loop_measure: int | None = None
    recommend_tempo_change: int = 0

class AICoachingService:
    @staticmethod
    async def generate_coaching(
        song_title: str,
        scores: ScoreBreakdown,
        tempo_metrics: TempoMetrics,
        mistakes: List[AnalysisMistake],
        measure_scores: Dict[int, float] = {}
    ) -> AICoachFeedback:
        """
        Creates prompt template using performance scoring data, submits to local Ollama,
        and parses structured teacher coaching.
        """
        mistakes_summary = "\n".join([f"- At {m.timestamp:.1f}s: {m.details}" for m in mistakes])
        measures_summary = "\n".join([f"- Measure {m_idx + 1}: Score {m_score:.1f}%" for m_idx, m_score in measure_scores.items()])
        
        prompt = f"""
You are a friendly, encouraging piano teacher. Analyze this student's piano performance and provide constructive, teacher-like coaching.
Return your output ONLY as a JSON object with this exact structure:
{{
  "summary": "Short 1-2 sentence overall encouraging summary.",
  "strengths": ["Strength point 1", "Strength point 2"],
  "improvements": ["Improvement point 1", "Improvement point 2"],
  "nextGoal": "One concrete practice instruction for their next attempt.",
  "recommend_loop_measure": null,
  "recommend_tempo_change": 0
}}

Notes for JSON schema:
- recommend_loop_measure: integer (e.g. 8) if a specific measure had many mistakes and should be looped, otherwise null.
- recommend_tempo_change: integer. -10 to slow down if overall score is < 80, 0 to keep the same, +10 if score > 95.

Performance Metadata:
- Piece: {song_title}
- Target BPM: {tempo_metrics.targetBpm}
- Average BPM: {tempo_metrics.averageBpm:.1f}
- Tempo Stability Score: {tempo_metrics.stabilityScore:.1f}%

Performance Scores:
- Pitch Accuracy: {scores.pitchScore}%
- Rhythm Accuracy: {scores.rhythmScore}%
- Tempo Stability: {scores.tempoScore}%
- Overall Evaluation: {scores.overallScore}%

Measure-by-Measure Performance:
{measures_summary}

Timing & Pitch Mistakes list:
{mistakes_summary}
Remember:
1. Praise their effort and state strengths first.
2. Address weaknesses objectively.
3. Suggest 2-3 specific exercises (e.g. slowing down tempo, playing one hand at a time).
4. Refer to specific measures in your feedback where scores are low or mistakes occur.
5. Provide a recommendation for `recommend_loop_measure` and `recommend_tempo_change` based on the scores.
"""


        response_txt = await generate_ollama_completion(prompt)
        
        # Fallback response if Ollama is unavailable
        fallback = AICoachFeedback(
            summary=f"Overall {scores.overallScore:.0f}%: pitch {scores.pitchScore:.0f}%, rhythm {scores.rhythmScore:.0f}%, tempo {scores.tempoScore:.0f}%.",
            strengths=[label for label, value in (("Pitch", scores.pitchScore), ("Rhythm", scores.rhythmScore),
                                                  ("Tempo", scores.tempoScore)) if value >= 80],
            improvements=[m.details for m in mistakes[:3]],
            nextGoal=f"Try practicing at {tempo_metrics.targetBpm - 5} BPM with a metronome to reinforce timing before speeding up.",
            recommend_loop_measure=None,
            recommend_tempo_change=-5 if scores.overallScore < 85 else 0
        )

        if not response_txt:
            return fallback

        try:
            parsed = json.loads(response_txt)
            return AICoachFeedback(
                summary=parsed.get("summary", fallback.summary),
                strengths=parsed.get("strengths", fallback.strengths),
                improvements=parsed.get("improvements", fallback.improvements),
                nextGoal=parsed.get("nextGoal", fallback.nextGoal),
                recommend_loop_measure=parsed.get("recommend_loop_measure"),
                recommend_tempo_change=parsed.get("recommend_tempo_change", 0)
            )
        except Exception as e:
            logger.error(f"Failed to parse Ollama JSON feedback response: {str(e)}")
            return fallback


EXERCISE_WORDS = {"locate_note": "finding", "note_match": "naming", "create_note": "placing", "pitch_order": "ordering",
                  "rhythm_tap": "tapping the rhythm for"}


def rule_feedback(facts: dict) -> str:
    """Deterministic coaching text built only from saved results; also the fallback when Ollama is down."""
    parts = [f"You scored {facts['score']}/1000, so you {'passed' if facts['passed'] else 'did not pass yet'} "
             f"(passing is {facts['pass_score']})."]
    slips = facts.get("missed_skills") or []
    if slips:
        slips = slips[:3]
        parts.append("Practise " + (", ".join(slips[:-1]) + " and " if len(slips) > 1 else "") + slips[-1] + " next.")
    song = facts.get("song") or {}
    if song.get("wrong_pairs"):
        target, played = song["wrong_pairs"][0]
        parts.append(f"You played {played} where the song needed {target}.")
    if song.get("early", 0) > song.get("late", 0):
        parts.append("You often pressed too early: wait for the note to reach the beat.")
    elif song.get("late", 0) > 0:
        parts.append("Some notes came a little late: try Wait mode, then Slow mode.")
    if song.get("missed"):
        parts.append(f"{song['missed']} note{'s were' if song['missed'] != 1 else ' was'} missed: use Listen First to hear the tune.")
    if not slips and not song.get("wrong_pairs") and not song.get("missed") and facts["passed"]:
        parts.append("Every answer was right. Move on to the next lesson.")
    return " ".join(parts)


NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def _name(midi: int) -> str:
    return f"{NOTE_NAMES[midi % 12]}{midi // 12 - 1}"


def song_session_facts(rows: list, starts: dict | None = None, bars: dict | None = None) -> dict:
    """Facts for one song run from its saved note results. starts/bars map transcription_note_id to time and bar."""
    starts, bars = starts or {}, bars or {}
    total = len(rows)
    correct = sum(row.result_type == "correct" for row in rows)
    counts = Counter(row.result_type for row in rows)
    wrong = Counter((row.expected_pitch, row.played_pitch) for row in rows
                    if row.result_type == "wrong_pitch" and row.played_pitch is not None)
    bar_mistakes = Counter(bars[row.transcription_note_id] for row in rows
                           if row.result_type != "correct" and bars.get(row.transcription_note_id) is not None)
    # Timing drift: on-time-pitch notes in song order; later notes ahead of earlier ones means speeding up.
    timed = sorted((starts[row.transcription_note_id], row.timing_offset_ms) for row in rows
                   if row.timing_offset_ms is not None and row.result_type in ("correct", "early", "late")
                   and row.transcription_note_id in starts)
    drift = 0
    if len(timed) >= 9:
        third = len(timed) // 3
        drift = round(sum(o for _, o in timed[-third:]) / third - sum(o for _, o in timed[:third]) / third)
    return {
        "total": total, "correct": correct, "accuracy": round(100 * correct / total) if total else 0,
        "early": counts["early"], "late": counts["late"], "missed": counts["missed"],
        "drift_ms": drift,
        "worst_bar": bar_mistakes.most_common(1)[0] if bar_mistakes else None,
        "wrong_pairs": [[_name(e), _name(p), n] for (e, p), n in wrong.most_common(3)],
    }


def song_feedback(facts: dict) -> str:
    """Deterministic end-of-song review: overall, tempo, the hardest bar, the commonest wrong key, what to do next."""
    if not facts["total"]:
        return "No notes were saved for this run, so there is nothing to review yet."
    parts = [f"You played {facts['correct']} of {facts['total']} notes right ({facts['accuracy']}%)."]
    if facts["drift_ms"] <= -200:
        parts.append("You sped up as the song went on: keep the beat steady to the end.")
    elif facts["drift_ms"] >= 200:
        parts.append("You slowed down as the song went on: keep the pace up to the end.")
    elif facts["early"] > max(2, facts["late"] * 2):
        parts.append("You often pressed too early: wait for each note to reach the line.")
    elif facts["late"] > max(2, facts["early"] * 2):
        parts.append("You were often a little late: look one note ahead.")
    if facts["wrong_pairs"]:
        target, played, times = facts["wrong_pairs"][0]
        parts.append(f"You played {played} where the song needs {target}" + (f" {times} times." if times > 1 else "."))
    if facts["missed"]:
        parts.append(f"{facts['missed']} note{'s were' if facts['missed'] != 1 else ' was'} missed.")
    if facts["worst_bar"]:
        bar, count = facts["worst_bar"]
        parts.append(f"Bar {bar} had the most mistakes ({count}). Loop it slowly, then play the song through again.")
    elif facts["accuracy"] >= 90:
        parts.append("Great run. Try it at full speed or move to the next stage.")
    return " ".join(parts)


async def encourage(plain: str, passed: bool) -> dict:
    """Ollama adds one encouraging sentence in front of the rule text; anything with a number or note name is dropped."""
    prompt = (
        "You are a kind piano teacher for a beginner. Write ONE short encouraging sentence (under 20 words) for a "
        f"learner who {'passed' if passed else 'has not passed yet'} and will now read this feedback: "
        f"\"{plain}\". Do not mention any numbers, scores, or note names. Return JSON: {{\"message\": \"...\"}}"
    )
    text = ""
    try:
        reply = json.loads(await generate_ollama_completion(prompt) or "{}")
        text = reply.get("message", "") if isinstance(reply, dict) else ""
    except ValueError:
        text = ""
    if not isinstance(text, str) or not (0 < len(text.strip()) <= 160) or re.search(r"\d|\b[A-G](#|b)?\b", text):
        return {"message": plain, "source": "rules"}
    return {"message": f"{text.strip()} {plain}", "source": "ollama"}


async def coach_message(facts: dict) -> dict:
    """Ollama adds one encouraging sentence; every fact comes from the rule text, which is also the fallback.

    A small model rephrasing facts can swap note names (seen in testing), so the model may not state facts at all:
    its sentence is dropped if it contains any number or note name.
    """
    return await encourage(rule_feedback(facts), facts["passed"])
