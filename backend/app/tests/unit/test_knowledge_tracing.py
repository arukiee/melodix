import json
from pathlib import Path

import pytest

torch = pytest.importorskip("torch")
from app.services.music_engine.knowledge_tracing import skill_sequences
from app.tests.benchmarks.knowledge_tracing import batch, pitch_loss, running_means, synthetic_learners, train


def test_weighted_bce_balances_absences_against_all_hits():
    logits = torch.zeros(4, requires_grad=True)
    targets = torch.tensor([0., 1., 1., 1.])
    pitch_loss(logits, targets, "weighted").backward()
    torch.testing.assert_close(logits.grad, torch.tensor([.25, -1/12, -1/12, -1/12]))
    with pytest.raises(ValueError):
        pitch_loss(logits, torch.ones(4), "weighted")


def test_focal_loss_downweights_easy_predictions_and_keeps_gradients_finite():
    logits = torch.tensor([0., 0.], requires_grad=True)
    targets = torch.tensor([0., 1.])
    torch.testing.assert_close(pitch_loss(logits, targets, "focal"), pitch_loss(logits, targets, "bce") / 4)
    extreme = torch.tensor([100., -100.], requires_grad=True)
    loss = pitch_loss(extreme, targets, "focal")
    loss.backward()
    torch.testing.assert_close(extreme.grad, torch.tensor([.5, -.5]))
    assert pitch_loss(-extreme, targets, "focal") < loss


def test_saved_studio_history_distinguishes_pitch_and_release():
    fixture = Path(__file__).resolve().parents[4] / "docs/library-verification/adaptive/adaptive-history.json"
    history = json.loads(fixture.read_text())["history"]
    skills = skill_sequences(history)
    assert skills["right", 67][:, 0].tolist() == [1, 0, 1]
    assert skills["right", 69][1].tolist() == [1, 0, 1, 1]
    assert skills["right", 64][0].tolist() == [1, 0, 0, 0]


def test_next_target_and_independent_histories():
    note = dict(event_id="a", hand="left", note="C4", played="C4", tags=["correct"])
    miss = dict(note, played=None, tags=["missed", "pitch_error"])
    first = [{"notes": [note, dict(note, hand="right"), dict(note, event_id=None), miss, note]}]
    assert set(skill_sequences(first)) == {("left", 60), ("right", 60)}
    x, y = batch([first, [{"notes": [miss, note]}]])
    assert x[:, :, 0].tolist() == [[1, 0], [0, 0]]
    assert running_means(x)[0, :, 0].tolist() == [1, .5]
    assert y.tolist() == [[0, 1], [1, -1]]
    with pytest.raises(ValueError):
        batch([[{"notes": [note]}], [{"notes": [miss]}]])


@pytest.mark.parametrize("objective", ["bce", "weighted", "focal"])
def test_trained_model_predicts_from_past_events_only(objective):
    with torch.random.fork_rng(devices=[]):
        torch.manual_seed(42)
        model = train(synthetic_learners(32, 3), objective)
    assert model.predict_next([]) == {}
    history = next(synthetic_learners(1, 4))
    before = model.predict_next(history[:3])
    assert len(before) == 4
    for key, seq in skill_sequences(history).items():
        assert 0 < before[key] < 1
        assert before[key] == pytest.approx(model(seq[None])[0, 2].sigmoid().item(), abs=1e-6)
