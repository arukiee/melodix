from typing import Dict, Any, List

class MissionBuilder:
    @staticmethod
    def generate_missions(parsed_data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Creates learning path mission blocks for the imported song package.
        """
        song_notes = [n["note"] for n in parsed_data.get("notes", [])]
        right = [n["note"] for n in parsed_data["notes"] if n.get("hand") != "LEFT"]
        target_bpm = parsed_data.get("bpm", 60)
        
        missions = [
            {
                "id": "auto-m1",
                "title": "Listen & Clapping Rhythm",
                "type": "listen",
                "bpm": target_bpm,
                "learningGoal": "Develop timing stability by clapping along.",
                "xpReward": 10
            },
            {
                "id": "auto-m2",
                "title": "Right Hand Practice",
                "type": "right_hand",
                "bpm": target_bpm - 10,
                "learningGoal": "Learn step intervals separately.",
                "xpReward": 25,
                "expectedNotes": right[:8]
            },
            {
                "id": "auto-m3",
                "title": "Complete Song Rehearsal",
                "type": "both_hands",
                "bpm": target_bpm,
                "learningGoal": "Perform the full piece with expression and steady dynamics.",
                "xpReward": 50,
                "expectedNotes": song_notes
            }
        ]
        if song_notes and "beat" in parsed_data["notes"][0]:
            missions[-1]["timedNotes"] = parsed_data["notes"]
        return missions
