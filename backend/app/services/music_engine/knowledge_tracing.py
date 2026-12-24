"""Offline next-pitch prediction. Never used to score a performance."""
from collections import defaultdict

import torch
from torch import nn

from .note_alignment import midi_number


def skill_sequences(history):
    """One learner's chronological performance_history[song_id][difficulty]."""
    skills = defaultdict(list)
    for attempt in history:
        for note in attempt.get("notes", []):
            pitch = midi_number(note)
            hand = note.get("hand")
            if not note.get("event_id") or pitch is None or hand not in ("left", "right"):
                continue  # Extra presses have no expected skill.
            tags = note["tags"]
            skills[hand, pitch].append([
                float(midi_number({"note": note.get("played")}) == pitch),
                float("timing_error" in tags),
                float(note.get("held") is not None),
                float("held_short" in tags),
            ])
    return {key: torch.tensor(rows) for key, rows in skills.items()}


class PitchLSTM(nn.Module):
    """Share the learning curve across skills, with fresh state per hand and pitch."""

    def __init__(self, input_size=4):
        super().__init__()
        self.memory = nn.LSTM(input_size, 16, batch_first=True)
        self.output = nn.Linear(16, 1)

    def forward(self, features):
        states, _ = self.memory(features)
        return self.output(states).squeeze(-1)

    @torch.inference_mode()
    def predict_next(self, history):
        """Return next pitch-success probabilities for observed skills only."""
        return {skill: self(sequence.unsqueeze(0))[0, -1].sigmoid().item()
                for skill, sequence in skill_sequences(history).items()}
