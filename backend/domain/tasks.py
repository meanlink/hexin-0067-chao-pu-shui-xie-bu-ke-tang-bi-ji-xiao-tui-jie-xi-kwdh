from core.errors import DomainError
from domain import model_batch
from domain.planning import plan


def run(conn, kind, payload):
    if kind == "estimate_cloth_fade":
        return plan(conn, payload["booking_id"])
    if kind == "fit_fade_model":
        return model_batch.run_fit(conn, payload["model_batch_id"])
    raise DomainError(400, "Unknown worker calculation")
