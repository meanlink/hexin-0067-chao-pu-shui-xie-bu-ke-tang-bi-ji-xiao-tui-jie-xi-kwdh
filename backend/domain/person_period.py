"""练习观察 -> 消退样本 -> 离散时间人时风险集。

助教隔几分钟才看一次水写布，因此消退时刻通常是区间删失的：
* 消退区间从“首次干净前最后见到笔迹”算到“首次干净”，起笔（minute=0）也算见到笔迹；
* 从未见到干净，则按“末次见到笔迹”右删失，退出刻不记消退事件；
* 沾过邻条湿痕（任一次观察 adjacent_wet）的练习整轮不入样。

原样本（合成时即按精确消退时刻生成）保留精确事件语义 exact=True；
结课补录按观察流派生，默认 exact=False，走区间删失口径。
"""
from math import log1p


def covariates(minute, weave, vent_open, stroke_layers):
    return [log1p(minute), float(weave == "dense"), float(vent_open), (stroke_layers - 2) / 2]


FEATURE_NAMES = ("log_minute", "dense_weave", "vent_open", "stroke_layers")


def derive_sample(run, observations):
    """把一轮练习的观察流压成一条消退样本。

    返回 None 表示该轮练习不入样（无观察、无可见见证或沾过邻条湿痕）。
    样本字段：code/weave/vent_open/stroke_layers +
      last_visible_minute L、first_clean_minute R（右删失时 R 为 None）、
      observed_fade、exact（精确事件仅原样本回填时置 True）。
    """
    if not observations or any(row["adjacent_wet"] for row in observations):
        return None
    ordered = sorted(observations, key=lambda row: row["minute"])
    visible = [row["minute"] for row in ordered if row["visible"]]
    clean = [row["minute"] for row in ordered if not row["visible"]]
    if not visible:
        # 没有任何“见到笔迹”的见证，无法定位消退区间，不入样。
        return None
    last_visible = max(visible)
    first_clean = min(clean) if clean else None
    if first_clean is not None and first_clean <= last_visible:
        raise ValueError(f"Run {run['code']} has a clean observation before its last visible mark")
    return {
        "code": run["code"],
        "weave": run["weave"],
        "vent_open": run["vent_open"],
        "stroke_layers": run["stroke_layers"],
        "last_visible_minute": last_visible,
        "first_clean_minute": first_clean,
        "observed_fade": first_clean is not None,
        # 原样本按精确消退时刻回填；结课补录只有隔几分钟的观察，只能区间删失。
        "exact": run.get("origin") == "original",
    }


def person_period_rows(sample):
    """把一条样本展开为 (特征, 目标, 权重) 人时行。

    右删失：1..L 每行 y=0、权重 1，退出刻不记消退事件。
    精确事件（exact）：1..R-1 为 y=0 权重 1，R 刻 y=1 权重 1。
    区间事件 (L, R]：1..L 为 y=0 权重 1；L+1..R 共 R-L 行，
    条件风险等权，每行 y=1/(R-L)、权重 1。
    """
    left = sample["last_visible_minute"]
    right = sample["first_clean_minute"]
    rows = []
    for minute in range(1, left + 1):
        rows.append((covariates(minute, sample["weave"], sample["vent_open"],
                                sample["stroke_layers"]), 0.0, 1.0))
    if right is None:
        return rows
    if sample.get("exact"):
        # 精确事件（回填原样本）：补齐 1..R-1 的在险零行，R 刻一行完整事件。
        for minute in range(left + 1, right):
            rows.append((covariates(minute, sample["weave"], sample["vent_open"],
                                    sample["stroke_layers"]), 0.0, 1.0))
        rows.append((covariates(right, sample["weave"], sample["vent_open"],
                                sample["stroke_layers"]), 1.0, 1.0))
        return rows
    width = right - left
    if width <= 0:
        raise ValueError(f"Sample {sample['code']} has an empty fade interval")
    for minute in range(left + 1, right + 1):
        rows.append((covariates(minute, sample["weave"], sample["vent_open"],
                                sample["stroke_layers"]), 1.0 / width, 1.0))
    return rows


def weighted_expansion(samples):
    """样本的加权人时展开，返回 (features, events, sample_weight)。

    逻辑回归只接受离散标签：区间内带权事件行取标签 1、权重 1/width；
    精确事件行为标签 1、权重 1；非事件行为标签 0、权重 1。
    """
    features, events, weights = [], [], []
    for sample in samples:
        for feature, target, weight in person_period_rows(sample):
            if target == 0.0:
                features.append(feature)
                events.append(0)
                weights.append(weight)
            else:
                features.append(feature)
                events.append(1)
                weights.append(weight * target)
    return features, events, weights
