"""Hierarchical dense source selector. The sixth address is abstention."""
import numpy as np

FEATURES = 512
SLOTS = 5
ENCODER_WIDTH = 1024
CONTEXT_WIDTH = 480
GROUP_RANGES = ((0, 2), (2, 4), (4, 5))


def masked_log_softmax(logits, mask):
    """Return both log probabilities and probabilities along the last axis."""
    eligible = np.where(mask, logits, -np.inf)
    maximum = np.max(eligible, axis=-1, keepdims=True)
    maximum = np.where(np.isfinite(maximum), maximum, 0.0)
    shifted = eligible - maximum
    denominator = np.maximum(np.exp(shifted).sum(axis=-1, keepdims=True), 1.0)
    logs = shifted - np.log(denominator)
    return logs, np.exp(logs)


def parameter_shapes(encoder_width, context_width):
    return {
        "encoder_in": (FEATURES, encoder_width),
        "encoder_in_bias": (encoder_width,),
        "encoder_out": (encoder_width, context_width),
        "encoder_out_bias": (context_width,),
        "null_weight": (context_width,),
        "coarse_weight": (context_width,),
        "coarse_bias": (3,),
        "fine_weight": (context_width,),
        "context_scale": (context_width,),
        "pair_identity": (2, context_width),
        "first_slot_bias": (2,),
    }



def probabilities(p, features, candidate_mask):
    """Compute probabilities for one ranked shortlist and its abstention address."""
    mask = candidate_mask[None, :]
    batch = 1
    preactivation = features @ p["encoder_in"] + p["encoder_in_bias"]
    wide = np.maximum(preactivation, 0.1 * preactivation)
    h = np.tanh(wide @ p["encoder_out"] + p["encoder_out_bias"])[None, :, :]
    active = h * mask[:, :, None]
    counts = np.stack([mask[:, a:b].sum(axis=1) for a, b in GROUP_RANGES], axis=1)
    divisors = np.maximum(counts, 1).astype(np.float32)
    group_means = np.stack([active[:, a:b].sum(axis=1) for a, b in GROUP_RANGES], axis=1)
    group_means /= divisors[:, :, None]
    page_divisor = np.maximum(counts.sum(axis=1, keepdims=True), 1).astype(np.float32)
    page_mean = active.sum(axis=1) / page_divisor

    # A null outcome is always eligible, including an empty shortlist.
    coarse_logits = np.column_stack((page_mean @ p["null_weight"],
                                     group_means @ p["coarse_weight"] + p["coarse_bias"]))
    coarse_mask = np.column_stack((np.ones(batch, dtype=bool), counts > 0))
    coarse_log, _ = masked_log_softmax(coarse_logits, coarse_mask)

    pairs = h[:, :4].reshape(batch, 2, 2, CONTEXT_WIDTH)
    context = np.tanh(group_means[:, :2] * p["context_scale"] + p["pair_identity"])
    direction = p["fine_weight"] + context * (CONTEXT_WIDTH**-0.5)
    fine_logits = (pairs * direction[:, :, None, :]).sum(axis=-1)
    fine_logits[:, :, 0] += p["first_slot_bias"]
    fine_log, _ = masked_log_softmax(fine_logits, mask[:, :4].reshape(batch, 2, 2))

    pair_mass = np.exp(coarse_log[:, 1:3, None] + fine_log).reshape(batch, 4)
    return np.column_stack((pair_mass, np.exp(coarse_log[:, 3]), np.exp(coarse_log[:, 0])))[0]
