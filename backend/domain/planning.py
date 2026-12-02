from core.errors import DomainError
from domain import booking_store, hazard, model_batch, zones


def plan(conn, item):
    booking = booking_store.booking(conn, item, lock=True)
    if booking["state"] != "queued":
        return {"state": booking["state"], "processed": False}
    # 复查认开单时生效的模型：始终使用预约钉住的批次系数。
    if booking["model_batch_id"] is None:
        conn.execute("UPDATE zone_turns SET state='unsupported' WHERE id=%s", (item,))
        return {"state": "unsupported", "reason": "The booking is not bound to a model batch"}
    batch = model_batch.get(conn, booking["model_batch_id"])
    # 复查认开单时生效的模型：即使该批后来退役，只要封存系数仍在就继续沿用。
    if not batch["coefficients"]:
        conn.execute("UPDATE zone_turns SET state='unsupported' WHERE id=%s", (item,))
        return {"state": "unsupported",
                "reason": "The bound model batch has no sealed coefficients"}
    zone = zones.zone(conn, booking["zone_code"])
    coefficients = {key: value for key, value in batch["coefficients"].items()
                    if key != "intercept"}
    intercept = batch["coefficients"]["intercept"]
    try:
        due, curve = hazard.curve(
            coefficients, intercept, zone["weave"], booking["vent_open"], booking["stroke_layers"],
        )
    except KeyError as error:
        raise DomainError(500, "The bound model batch is missing a coefficient") from error
    with conn.cursor() as cursor:
        cursor.executemany(
            "INSERT INTO wait_probabilities(booking_id,minute,hazard,faded_probability) "
            "VALUES (%s,%s,%s,%s)", [(item, *row) for row in curve],
        )
    state = "waiting" if due is not None else "unsupported"
    conn.execute(
        "UPDATE zone_turns SET state=%s,suggested_minute=%s,model_digest=%s WHERE id=%s",
        (state, due, batch["digest"], item),
    )
    return {"state": state, "method": "Discrete-time person-period logistic hazard",
            "earliest_minute": due, "model_batch_id": batch["id"], "model_batch_code": batch["code"],
            "reference_rows": batch["sample_count"], "censored": batch["censored_count"],
            "digest": batch["digest"],
            "curve": [{"minute": m, "hazard": h, "faded_probability": p} for m, h, p in curve]}
