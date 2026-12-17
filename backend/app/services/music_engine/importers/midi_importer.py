from io import BytesIO
from typing import Any, Dict, List

from fastapi import HTTPException

from app.services.music_engine.importers.base_importer import BaseImporter


class MIDIImporter(BaseImporter):
    def parse(self, file_content: bytes) -> Dict[str, Any]:
        import pretty_midi

        try:
            score = pretty_midi.PrettyMIDI(BytesIO(file_content))
        except (ValueError, OSError, EOFError, IndexError, KeyError, RuntimeError, ZeroDivisionError) as exc:
            raise HTTPException(status_code=400, detail="Invalid MIDI file.") from exc

        notes = []
        for track in score.instruments:
            if track.is_drum:
                continue
            label = track.name.strip().lower().replace("_", " ")
            # Unlabelled notes stay together for review. Pitch alone cannot establish a hand.
            hand = "LEFT" if label in {"left", "left hand", "lh"} else "RIGHT"
            for note in track.notes:
                start = int(score.time_to_tick(note.start))
                end = int(score.time_to_tick(note.end))
                notes.append({
                    "note": pretty_midi.note_number_to_name(note.pitch),
                    "midi": note.pitch, "hand": hand, "beat": start / score.resolution,
                    "duration": (end - start) / score.resolution,
                    "measure": start // (4 * score.resolution),
                })
        if not notes:
            raise HTTPException(status_code=422, detail="MIDI contains no playable notes.")
        notes.sort(key=lambda note: (note["beat"], note["midi"]))
        sections = self._chunk_into_sections(notes)
        # Studio uses a single selected tempo, preserving the score's beat positions.
        return {
            "composer": "Unknown",
            "bpm": max(1, round(float(score.get_tempo_changes()[1][0]))),
            "notes": notes, "sections": sections,
            "steps": self._generate_12_stage_steps(sections),
        }

    def _chunk_into_sections(self, notes: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        sections = []
        if not notes:
            return sections
        max_measure = max([n.get("measure", 0) for n in notes])
        for i in range(0, max_measure + 1, 4):
            section_title = f"Measures {i+1}-{i+4}"
            if i == 0:
                section_title = "Intro"
            elif i == max_measure - (max_measure % 4):
                section_title = "Ending"
            sections.append({
                "id": f"sec-{i}",
                "title": section_title,
                "start_measure": i,
                "end_measure": i + 3
            })
        return sections

    def _generate_12_stage_steps(self, sections: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        stages = [
            {"id": 1, "name": "Listen", "type": "listen", "tempo_pct": 50, "hand": "both"},
            {"id": 2, "name": "Watch", "type": "watch", "tempo_pct": 50, "hand": "both"},
            {"id": 3, "name": "Single Notes", "type": "interactive_single", "tempo_pct": 0, "hand": "both"},
            {"id": 4, "name": "Right Hand (Slow)", "type": "practice", "tempo_pct": 40, "hand": "right"},
            {"id": 5, "name": "Right Hand (Target)", "type": "practice", "tempo_pct": 100, "hand": "right"},
            {"id": 6, "name": "Left Hand (Slow)", "type": "practice", "tempo_pct": 40, "hand": "left"},
            {"id": 7, "name": "Left Hand (Target)", "type": "practice", "tempo_pct": 100, "hand": "left"},
            {"id": 8, "name": "Hands Together (Slow)", "type": "practice", "tempo_pct": 40, "hand": "both"},
            {"id": 9, "name": "Hands Together (Mid)", "type": "practice", "tempo_pct": 70, "hand": "both"},
            {"id": 10, "name": "Hands Together (Target)", "type": "practice", "tempo_pct": 100, "hand": "both"},
        ]
        steps = []
        for sec in sections:
            for st in stages:
                steps.append({
                    "id": f"{sec['id']}-stage-{st['id']}",
                    "section_id": sec["id"],
                    "stage_id": st["id"],
                    "name": f"{sec['title']} - {st['name']}",
                    "type": st["type"],
                    "tempo_pct": st["tempo_pct"],
                    "hand": st["hand"]
                })
        return steps
