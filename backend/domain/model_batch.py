"""消退模型批次：提交封存、异步拟合、条件生效与失败重试。"""
from psycopg.types.json import Jsonb
from psycopg.errors import UniqueViolation

from core.errors import DomainError
from core.jobs import enqueue
from domain import hazard, practice

BATCH_FIELDS = ("id,code,note,status,error,digest,sample_count,excluded_contaminated,"
                "event_count,censored_count,coefficients,sealed_samples,activated_at,"
                "created_at,completed_at")
LIST_FIELDS = ("id,code,note,status,error,digest,sample_count,excluded_contaminated,"
               "event_count,censored_count,coefficients,activated_at,created_at,completed_at")


def active_batch(conn, *, lock=False):
    sql = f"SELECT {BATCH_FIELDS} FROM model_batches WHERE status='active'"
    if lock:
        sql += " ORDER BY id DESC LIMIT 1 FOR UPDATE"
    else:
        sql += " ORDER BY id DESC LIMIT 1"
    return conn.execute(sql).fetchone()


def get(conn, batch_id, *, lock=False):
    sql = f"SELECT {BATCH_FIELDS} FROM model_batches WHERE id=%s"
    if lock:
        sql += " FOR UPDATE"
    row = conn.execute(sql, (batch_id,)).fetchone()
    if row is None:
        raise DomainError(404, "Model batch not found")
    return row


def submit(conn, body, actor):
    """登记一个拟合批次：先封存当前全部合格样本，再排队异步拟合。"""
    if conn.execute("SELECT id FROM model_batches WHERE code=%s", (body.code,)).fetchone():
        raise DomainError(409, "Model batch code already exists")
    samples, excluded = practice.seal_samples(conn)
    row = conn.execute(
        "INSERT INTO model_batches(code,note,sealed_samples,sample_count,excluded_contaminated,"
        "event_count,censored_count,status) VALUES (%s,%s,%s,%s,%s,%s,%s,'fitting') RETURNING id",
        (body.code, body.note, Jsonb(samples), len(samples), excluded,
         sum(1 for s in samples if s["observed_fade"]),
         sum(1 for s in samples if not s["observed_fade"])),
    ).fetchone()
    job = enqueue(conn, "fit_fade_model", {"model_batch_id": row["id"], "requested_by": actor})
    return {"model_batch_id": row["id"], "job_id": job["id"], "status": "fitting",
            "sample_count": len(samples), "excluded_contaminated": excluded}


def run_fit(conn, batch_id):
    """worker 执行：用封存样本拟合，且仅在当前没有任何生效批次时激活。"""
    batch = get(conn, batch_id, lock=True)
    if batch["status"] != "fitting":
        return {"model_batch_id": batch_id, "processed": False, "status": batch["status"]}
    try:
        fitted = hazard.fit(batch["sealed_samples"])
    except ValueError as error:
        conn.execute(
            "UPDATE model_batches SET status='failed',error=%s,completed_at=now() WHERE id=%s",
            (str(error), batch_id),
        )
        return {"model_batch_id": batch_id, "status": "failed", "error": str(error)}
    # 条件生效：任一已生效批次存在时都让位——旧批晚算完也不能顶掉已生效的新批。
    active = active_batch(conn, lock=True)
    if active is not None:
        conn.execute(
            "UPDATE model_batches SET status='failed',error=%s,coefficients=%s,digest=%s,"
            "completed_at=now() WHERE id=%s",
            ("A model batch is already active", Jsonb(fitted["coefficients"]),
             fitted["digest"], batch_id),
        )
        return {"model_batch_id": batch_id, "status": "failed",
                "error": "A model batch is already active"}
    try:
        conn.execute(
            "UPDATE model_batches SET status='active',coefficients=%s,digest=%s,activated_at=now(),"
            "completed_at=now(),error=NULL WHERE id=%s",
            (Jsonb({"intercept": fitted["intercept"], **fitted["coefficients"]}),
             fitted["digest"], batch_id),
        )
    except UniqueViolation:
        # 并发兜底：部分唯一索引保证同一时刻只有一个生效批次。
        conn.execute(
            "UPDATE model_batches SET status='failed',error=%s,coefficients=%s,digest=%s,"
            "completed_at=now() WHERE id=%s",
            ("A model batch is already active", Jsonb(fitted["coefficients"]),
             fitted["digest"], batch_id),
        )
        return {"model_batch_id": batch_id, "status": "failed",
                "error": "A model batch is already active"}
    return {"model_batch_id": batch_id, "status": "active", "digest": fitted["digest"],
            "sample_count": fitted["sample_count"], "at_risk_rows": fitted["at_risk_rows"]}


def retry(conn, batch_id, actor):
    """拟合失败后，用该批封存的原批样本重新排队拟合（不重新取样）。

    仅“拟合本身失败”（error 不是让位原因）的批次可重试；若已有其他批次生效，
    重试旧批没有意义，直接拒绝。
    """
    batch = get(conn, batch_id, lock=True)
    if batch["status"] != "failed":
        raise DomainError(409, "Only a failed model batch can be retried")
    if active_batch(conn) is not None:
        raise DomainError(409, "An active model batch already exists; create a new batch instead")
    conn.execute(
        "UPDATE model_batches SET status='fitting',error=NULL,completed_at=NULL WHERE id=%s",
        (batch_id,),
    )
    job = enqueue(conn, "fit_fade_model", {"model_batch_id": batch_id, "requested_by": actor,
                                           "retried_from": batch_id})
    return {"model_batch_id": batch_id, "job_id": job["id"], "status": "fitting",
            "sample_count": batch["sample_count"]}


def list_batches(conn):
    return conn.execute(
        f"SELECT {LIST_FIELDS} FROM model_batches ORDER BY id DESC"
    ).fetchall()
