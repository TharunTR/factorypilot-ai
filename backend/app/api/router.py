"""Versioned API router aggregation."""

from fastapi import APIRouter

from app.api.ai import router as ai_router
from app.api.analytics import router as analytics_router
from app.api.auth import router as auth_router
from app.api.health import router as health_router
from app.api.machines import router as machines_router
from app.api.work_orders import router as work_orders_router

api_v1_router = APIRouter()
api_v1_router.include_router(health_router)
api_v1_router.include_router(auth_router)
api_v1_router.include_router(machines_router)
api_v1_router.include_router(work_orders_router)
api_v1_router.include_router(analytics_router)
api_v1_router.include_router(ai_router)
