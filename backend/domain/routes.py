from fastapi import APIRouter

from domain import booking_routes, model_batch_routes, practice_routes, zone_routes

router = APIRouter()
router.include_router(zone_routes.router)
router.include_router(booking_routes.router)
router.include_router(practice_routes.router)
router.include_router(model_batch_routes.router)
