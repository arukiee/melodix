"""Run from backend with python -m app.tests.benchmarks.knowledge_tracing."""
from random import Random

import torch
from torch.nn.utils.rnn import pad_sequence

from app.services.music_engine.knowledge_tracing import PitchLSTM, skill_sequences


def synthetic_learners(count, seed):
    rng = Random(seed)
    for _ in range(count):
        history = []
        skills = [(hand, note, rng.uniform(.2, .95))
                  for hand, note in [('left', 'C3'), ('right', 'C4'), ('right', 'D4'), ('right', 'E4')]]
        for _ in range(rng.randint(8, 20)):
            notes = []
            for hand, note, ability in skills:
                hit = rng.random() < ability
                tags = [] if hit else ["missed", "pitch_error"]
                if hit and rng.random() > ability:
                    tags.append("timing_error")
                held = .4 if hit and rng.random() < .8 else None
                if held and rng.random() > ability:
                    held = .1
                    tags.append("held_short")
                notes.append(dict(event_id=note, hand=hand, note=note, played=note if hit else None,
                                  tags=tags or ["correct"], held=held))
            history.append({"notes": notes})
        yield history


def batch(histories):
    sequences = [seq for history in histories for seq in skill_sequences(history).values() if len(seq) > 1]
    if not sequences:
        raise ValueError("Need a repeated hand and pitch for at least one learner")
    # Each prefix predicts only the following event. Ignore padded targets.
    inputs = pad_sequence([seq[:-1] for seq in sequences], batch_first=True)
    labels = pad_sequence([seq[1:, 0] for seq in sequences], batch_first=True, padding_value=-1)
    return inputs, labels


def pitch_loss(logits, targets, objective):
    bce = torch.nn.functional.binary_cross_entropy_with_logits(logits, targets, reduction="none")
    if objective == "weighted":
        # 0 means absent. Give each class half the total weight in this training fold.
        hits = targets == 1
        if not hits.any() or hits.all():
            raise ValueError("Weighted BCE requires both pitch outcomes")
        return (bce[hits].mean() + bce[~hits].mean()) / 2
    if objective == "focal":
        # exp(-BCE) is the probability of the observed class. Gamma 2, no class weights.
        return (bce * torch.expm1(-bce).square()).mean()
    if objective != "bce":
        raise ValueError(f"Unknown objective {objective}")
    return bce.mean()


def train(histories, objective="bce"):
    return fit_lstm(*batch(histories), objective)


def fit_lstm(features, labels, objective):
    model = PitchLSTM(features.size(-1))
    optimizer = torch.optim.Adam(model.parameters(), lr=.02)
    valid = labels >= 0
    targets = labels[valid]
    for _ in range(60):
        optimizer.zero_grad()
        loss = pitch_loss(model(features)[valid], targets, objective)
        loss.backward()
        optimizer.step()
    return model.eval()


def running_means(features):
    return features.cumsum(1) / torch.arange(1, features.size(1) + 1)[None, :, None]


def logistic_baseline(histories):
    features, labels = batch(histories)
    return fit_logistic(running_means(features), labels)


def fit_logistic(features, labels):
    valid = labels >= 0
    x = features[valid]
    model = torch.nn.Linear(x.size(-1), 1)
    optimizer = torch.optim.LBFGS(model.parameters(), line_search_fn="strong_wolfe")

    def closure():
        optimizer.zero_grad()
        loss = torch.nn.functional.binary_cross_entropy_with_logits(model(x).squeeze(-1), labels[valid])
        loss.backward()
        return loss

    optimizer.step(closure)
    return model.eval()


if __name__ == "__main__":
    torch.set_num_threads(1)
    torch.manual_seed(42)
    learners = list(synthetic_learners(256, 1))
    model = train(learners)
    baseline = logistic_baseline(learners)
    features, labels = batch(synthetic_learners(64, 2))
    valid = labels >= 0
    # Laplace-smoothed hit rate through the current event only.
    rate = (1 + features[:, :, 0].cumsum(1)) / (2 + torch.arange(1, labels.size(1) + 1))
    print("Synthetic only. Held-out next-note predictions", valid.sum().item())
    with torch.inference_mode():
        logistic = baseline(running_means(features)).squeeze(-1).sigmoid()
        for name, prob in [("Hit rate", rate), ("Logistic", logistic), ("LSTM", model(features).sigmoid())]:
            p, y = prob[valid], labels[valid]
            print(name, "Brier %.4f, accuracy %.2f%%" % (
                (p-y).square().mean(), 100*((p >= .5) == y).float().mean()))
