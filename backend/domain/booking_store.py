from core.errors import DomainError


def booking(conn, item, *, lock=False):
    sql = "SELECT * FROM zone_turns WHERE id=%s"
    if lock:
        sql += " FOR UPDATE"
    row = conn.execute(sql, (item,)).fetchone()
    if row is None:
        raise DomainError(404, "Water transition booking not found")
    return row


def detail(conn, item):
    row = booking(conn, item)
    row["waiting_curve"] = conn.execute(
        "SELECT minute,hazard,faded_probability FROM wait_probabilities WHERE booking_id=%s ORDER BY minute",
        (item,),
    ).fetchall()
    row["tests"] = conn.execute(
        "SELECT c.*,ARRAY(SELECT w.contrast_milli FROM contrast_marks w WHERE w.check_id=c.id ORDER BY stroke) "
        "AS contrasts FROM fading_checks c WHERE c.booking_id=%s ORDER BY minute", (item,),
    ).fetchall()
    row["dividers"] = conn.execute(
        "SELECT * FROM cloth_dividers WHERE booking_id=%s ORDER BY installed_minute", (item,),
    ).fetchall()
    row["handoff"] = conn.execute(
        "SELECT * FROM zone_transfers WHERE booking_id=%s", (item,),
    ).fetchone()
    # 查预约接口能看到所用模型批次（开单时钉住、复查沿用的那一批）。
    if row["model_batch_id"] is not None:
        row["model_batch"] = conn.execute(
            "SELECT id,code,status,digest,activated_at FROM model_batches WHERE id=%s",
            (row["model_batch_id"],),
        ).fetchone()
    else:
        row["model_batch"] = None
    return row
