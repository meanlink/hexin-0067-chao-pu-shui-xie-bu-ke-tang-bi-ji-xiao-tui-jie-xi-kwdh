from domain import model_batch, practice
from domain.demo import reference


def seed(conn, actor_id=None):
    with conn.cursor() as cursor:
        cursor.executemany(
            "INSERT INTO cloth_zones(code,label,cloth_ref,weave,ghost_limit) VALUES (%s,%s,%s,%s,%s) "
            "ON CONFLICT (code) DO NOTHING",
            [("STRIP-NORTH", "同布北侧笔迹区", "CLOTH-7", "open", 115),
             ("STRIP-SOUTH", "同布南侧笔迹区", "CLOTH-7", "open", 115),
             ("STRIP-DENSE", "密织演练布条", "CLOTH-9", "dense", 95)],
        )
    actor = actor_id or conn.execute("SELECT id FROM users ORDER BY id LIMIT 1").fetchone()["id"]
    # 原样本回填成练习轮次：起笔 minute=0 见到笔迹，end_minute 为末次观察。
    for code, weave, vent_open, passes, end_minute, observed_fade in reference():
        if conn.execute("SELECT 1 FROM practice_runs WHERE code=%s", (code,)).fetchone():
            continue
        run = conn.execute(
            "INSERT INTO practice_runs(code,weave,vent_open,stroke_layers,origin,contaminated,recorded_by) "
            "VALUES (%s,%s,%s,%s,'original',false,%s) RETURNING id",
            (code, weave, vent_open, passes, actor),
        ).fetchone()
        conn.execute(
            "INSERT INTO practice_observations(run_id,minute,visible,adjacent_wet,observed_by) "
            "VALUES (%s,0,true,false,%s),(%s,%s,%s,false,%s)",
            (run["id"], actor, run["id"], end_minute, observed_fade, actor),
        )
    _ensure_baseline_batch(conn)


def _ensure_baseline_batch(conn):
    """封存当前样本建立首个模型批次；已存在任何批次则保持现状。"""
    if conn.execute("SELECT 1 FROM model_batches LIMIT 1").fetchone():
        return
    samples, excluded = practice.seal_samples(conn)
    from psycopg.types.json import Jsonb

    row = conn.execute(
        "INSERT INTO model_batches(code,note,sealed_samples,sample_count,excluded_contaminated,"
        "event_count,censored_count,status) VALUES (%s,%s,%s,%s,%s,%s,%s,'fitting') RETURNING id",
        ("MODEL-BASELINE", "初始原样本基线批次", Jsonb(samples), len(samples), excluded,
         sum(1 for s in samples if s["observed_fade"]),
         sum(1 for s in samples if not s["observed_fade"])),
    ).fetchone()
    model_batch.run_fit(conn, row["id"])
