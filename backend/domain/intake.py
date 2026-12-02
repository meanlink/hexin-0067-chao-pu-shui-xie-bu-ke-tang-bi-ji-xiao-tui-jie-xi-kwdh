from core.errors import DomainError
from core.jobs import enqueue
from domain import model_batch, zones
from domain.contracts import BookingIn


def reserve(conn, body: BookingIn, actor):
    zones.zone(conn, body.zone_code, lock=True)
    # 预约照常开单：钉住开单时生效的模型批次，复查始终认这一批。
    batch = model_batch.active_batch(conn)
    if batch is None:
        raise DomainError(409, "No active fade model batch is available yet")
    row = conn.execute(
        "INSERT INTO zone_turns(reference,zone_code,next_group,departing_group,vent_open,"
        "stroke_layers,requested_by,model_batch_id) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
        (body.reference, body.zone_code, body.next_group, body.departing_group, body.vent_open,
         body.stroke_layers, actor, batch["id"]),
    ).fetchone()
    job = enqueue(conn, "estimate_cloth_fade", {"booking_id": row["id"]})
    conn.execute("UPDATE zone_turns SET job_id=%s WHERE id=%s", (job["id"], row["id"]))
    return {"booking_id": row["id"], "job_id": job["id"],
            "model_batch_id": batch["id"], "model_batch_code": batch["code"]}
