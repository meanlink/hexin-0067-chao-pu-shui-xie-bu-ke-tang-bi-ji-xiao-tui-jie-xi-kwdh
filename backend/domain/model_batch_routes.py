from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from domain import model_batch
from domain.contracts import ModelBatchIn

router = APIRouter(prefix="/model-batches", tags=["Fade model fitting batches"])


@router.post("", status_code=202)
def submit(body: ModelBatchIn, user=Depends(allow("admin"))):
    """两批拟合同时提交：登记后各自排队，封存样本随批固化。"""
    with transaction() as conn:
        return model_batch.submit(conn, body, user["id"])


@router.get("")
def listing(_user=Depends(allow())):
    with transaction() as conn:
        return model_batch.list_batches(conn)


@router.get("/active")
def active(_user=Depends(allow())):
    with transaction() as conn:
        batch = model_batch.active_batch(conn)
        if batch is None:
            return {"active": False}
        return {"active": True, "batch": batch}


@router.get("/{batch_id}")
def detail(batch_id: int, _user=Depends(allow())):
    with transaction() as conn:
        return model_batch.get(conn, batch_id)


@router.post("/{batch_id}/retry", status_code=202)
def retry(batch_id: int, user=Depends(allow("admin"))):
    """拟合失败后用封存的原批样本重试，不重新取样。"""
    with transaction() as conn:
        return model_batch.retry(conn, batch_id, user["id"])
