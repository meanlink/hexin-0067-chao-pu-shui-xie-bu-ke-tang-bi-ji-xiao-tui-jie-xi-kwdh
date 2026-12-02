"""练习轮次登记与模型批次样本封存。"""
from core.errors import DomainError
from domain import person_period

RUN_FIELDS = "id,code,weave,vent_open,stroke_layers,origin,contaminated,recorded_by,recorded_at"


def register_run(conn, body, actor):
    existing = conn.execute("SELECT id FROM practice_runs WHERE code=%s", (body.code,)).fetchone()
    if existing is not None:
        raise DomainError(409, "Practice run code already exists")
    run = conn.execute(
        "INSERT INTO practice_runs(code,weave,vent_open,stroke_layers,origin,contaminated,recorded_by) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id",
        (body.code, body.weave, body.vent_open, body.stroke_layers, body.origin,
         any(row.adjacent_wet for row in body.observations), actor),
    ).fetchone()
    with conn.cursor() as cursor:
        cursor.executemany(
            "INSERT INTO practice_observations(run_id,minute,visible,adjacent_wet,observed_by) "
            "VALUES (%s,%s,%s,%s,%s)",
            [(run["id"], row.minute, row.visible, row.adjacent_wet, actor) for row in body.observations],
        )
    return detail(conn, run["id"])


def detail(conn, run_id):
    run = conn.execute(f"SELECT {RUN_FIELDS} FROM practice_runs WHERE id=%s", (run_id,)).fetchone()
    if run is None:
        raise DomainError(404, "Practice run not found")
    run["observations"] = conn.execute(
        "SELECT minute,visible,adjacent_wet,observed_by FROM practice_observations "
        "WHERE run_id=%s ORDER BY minute", (run_id,),
    ).fetchall()
    return run


def list_runs(conn):
    runs = conn.execute(f"SELECT {RUN_FIELDS} FROM practice_runs ORDER BY id").fetchall()
    for run in runs:
        run["observations"] = conn.execute(
            "SELECT minute,visible,adjacent_wet,observed_by FROM practice_observations "
            "WHERE run_id=%s ORDER BY minute", (run["id"],),
        ).fetchall()
    return runs


def seal_samples(conn):
    """读取全部练习轮次，按区间删失口径派生入样数据。

    沾过邻条湿痕的练习整轮剔除；无有效观察的轮次同样不入样。
    返回 (samples, excluded_contaminated)。
    """
    runs = list_runs(conn)
    samples, excluded = [], 0
    for run in runs:
        if run["contaminated"]:
            excluded += 1
            continue
        sample = person_period.derive_sample(run, run["observations"])
        if sample is None:
            continue
        samples.append(sample)
    samples.sort(key=lambda row: row["code"])
    return samples, excluded
