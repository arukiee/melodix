import tempfile
import unittest
from collections import Counter
from pathlib import Path

from scripts.labels import CLIPS, derive_labels, read_audacity_labels


def note(onset, pitch):
    return {"onset_time": onset, "offset_time": onset + .35, "pitch": pitch}


class RecordingTests(unittest.TestCase):
    def test_mistakes_from_reference_time_and_played_notes(self):
        expected = [note(i, 60) for i in range(1, 6)]
        played = [note(1.1, 60), note(1.85, 60), note(3.15, 60), note(4, 61)]
        planted = [
            {"index": 1, "label": "early"}, {"index": 2, "label": "late"},
            {"index": 3, "label": "wrong_pitch", "pitch": 61}, {"index": 4, "label": "missed"},
        ]
        self.assertEqual([row["label"] for row in derive_labels(expected, played, planted)],
                         ["correct", "early", "late", "wrong_pitch", "missed"])
        played[3]["pitch"] = 62
        with self.assertRaisesRegex(ValueError, "planted substitute"):
            derive_labels(expected, played, planted)

    def test_chord_labels_allow_different_key_press_order(self):
        expected = [note(1, pitch) for pitch in (60, 64, 67)]
        played = [note(1, 67), note(1.02, 60), note(1.04, 64)]
        self.assertTrue(all(row["label"] == "correct" for row in derive_labels(expected, played, [])))

    def test_candidate_template_is_not_a_reviewed_pitch_label(self):
        with tempfile.TemporaryDirectory() as dir:
            labels = Path(dir) / "labels.txt"
            labels.write_text("1.00\t1.35\tDRAFT-1\n")
            with self.assertRaises(ValueError):
                read_audacity_labels(labels)
            labels.write_text("1.00\t1.35\t60\n")
            self.assertEqual(read_audacity_labels(labels), [note(1, 60)])

    def test_planted_midi_edits_keep_reference_and_played_notes_separate(self):
        import mido
        from scripts.render_synthetic import HOLDOUT, MISTAKES, benchmark_cases, make_midi

        cases = list(benchmark_cases())
        self.assertEqual(Counter(family in HOLDOUT for _, family, _, _ in cases), {True: 12, False: 12})
        with tempfile.TemporaryDirectory() as dirname:
            root = Path(dirname)
            for clip_id, family, pitches, mutation in cases:
                if mutation is None:
                    continue
                with self.subTest(clip=clip_id):
                    expected = make_midi(root / "expected.mid", pitches)
                    path = root / "played.mid"
                    played = make_midi(path, pitches, mutation)
                    clock = 0
                    onsets = []
                    active = {}
                    for message in mido.MidiFile(path):
                        clock += message.time
                        if message.type == "note_on":
                            active[message.note] = clock
                        if message.type == "note_off":
                            onsets.append((active.pop(message.note), clock, message.note))
                    self.assertEqual(len(onsets), len(played))
                    for (onset, offset, pitch), note in zip(sorted(onsets), played):
                        self.assertEqual(pitch, note["pitch"])
                        self.assertAlmostEqual(onset, note["onset_time"])
                        self.assertAlmostEqual(offset, note["offset_time"])
                    labels = derive_labels(expected, played, [mutation])
                    self.assertEqual([row["label"] for row in labels if row["label"] in MISTAKES],
                                     [mutation["label"]])

    def test_tune_and_holdout_counts_and_shared_phrases(self):
        counts = Counter((clip["dataset"], clip["split"]) for clip in CLIPS.values())
        self.assertEqual(counts, {
            ("melodix", "setup"): 4, ("melodix", "tune"): 20, ("melodix", "holdout"): 12,
            ("garageband", "setup"): 1, ("garageband", "tune"): 12, ("garageband", "holdout"): 8,
        })
        for i in range(1, 17):
            self.assertEqual(CLIPS[f"m{i:02}-sampled"]["split"], CLIPS[f"g{i:02}"]["split"])
            self.assertEqual(CLIPS[f"m{i:02}-synthesized"]["split"], CLIPS[f"g{i:02}"]["split"])
