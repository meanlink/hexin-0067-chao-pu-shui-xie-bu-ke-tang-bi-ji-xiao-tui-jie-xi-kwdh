from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from domain import practice
from domain.contracts import PracticeRunIn

router = APIRouter(prefix="/practice-runs", tags=["Practice observations and sealed samples"])


@router.post("", status_code=201)
def register(body: PracticeRunIn, user=Depends(allow("operator"))):
    with transaction() as conn:
        return practice.register_run(conn, body, user["id"])


@router.get("")
def listing(_user=Depends(allow())):
    with transaction() as conn:
        return practice.list_runs(conn)


@router.get("/{run_id}")
def detail(run_id: int, _user=Depends(allow())):
    with transaction() as conn:
        return practice.detail(conn, run_id)
