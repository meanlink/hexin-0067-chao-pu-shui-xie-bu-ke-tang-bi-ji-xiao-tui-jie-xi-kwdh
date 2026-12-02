"""消退模型拟合与曲线预测。

模型只在模型批次提交时由 worker 拟合一次，结果（系数）封存到 model_batches；
开单与复查都复用批次系数，不再即时重拟合。
"""
from hashlib import sha256
import json

import numpy as np
from sklearn.linear_model import LogisticRegression

from domain.person_period import FEATURE_NAMES, weighted_expansion

MIN_SAMPLES = 40
MIN_EACH_KIND = 8
MAX_MINUTE = 12


class FitError(ValueError):
    """封存样本不足以支撑稳定拟合。"""


def sample_digest(samples):
    return sha256(json.dumps(samples, sort_keys=True).encode()).hexdigest()


def fit(samples):
    """对封存样本拟合离散时间逻辑风险模型。

    返回 dict：coefficients/intercept/digest/counts/at_risk_rows。
    样本量或事件/删失任一一边不足、或模型未收敛时抛 FitError。
    """
    events = sum(1 for row in samples if row["observed_fade"])
    censored = len(samples) - events
    if len(samples) < MIN_SAMPLES or min(events, censored) < MIN_EACH_KIND:
        raise FitError("Stable and censored reference runs are both required")
    features, targets, weights = weighted_expansion(samples)
    model = LogisticRegression(C=4.0, max_iter=500, random_state=67)
    model.fit(features, targets, sample_weight=weights)
    if model.n_iter_[0] >= model.max_iter:
        raise FitError("The fade model did not converge")
    coefficients = {
        name: round(float(value), 10)
        for name, value in zip(FEATURE_NAMES, model.coef_[0], strict=True)
    }
    return {
        "coefficients": coefficients,
        "intercept": round(float(model.intercept_[0]), 10),
        "digest": sample_digest(samples),
        "sample_count": len(samples),
        "event_count": events,
        "censored_count": censored,
        "at_risk_rows": len(features),
    }


def _logit(coef, intercept, minute, weave, vent_open, passes):
    from math import exp

    from domain.person_period import FEATURE_NAMES, covariates

    feature = covariates(minute, weave, vent_open, passes)
    z = intercept + sum(coef[name] * value for name, value in zip(FEATURE_NAMES, feature, strict=True))
    return 1 / (1 + exp(-z))


def curve(coef, intercept, weave, vent_open, passes, *, threshold=0.75, max_minute=MAX_MINUTE):
    """按封存系数输出 1..max_minute 的离散风险与累积消退概率，及达标最早分钟。"""
    hazards = [
        _logit(coef, intercept, minute, weave, vent_open, passes)
        for minute in range(1, max_minute + 1)
    ]
    stable = 1 - np.cumprod(1 - np.asarray(hazards))
    rows = [
        (minute, round(float(h), 8), round(float(s), 8))
        for minute, (h, s) in enumerate(zip(hazards, stable, strict=True), 1)
    ]
    due = next((minute for minute, _h, probability in rows if probability >= threshold), None)
    return due, rows
