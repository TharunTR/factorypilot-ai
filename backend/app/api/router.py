"""Versioned API router aggregation."""

from fastapi import APIRouter

from app.api.ai import router as ai_router
from app.api.analytics import router as analytics_router
from app.api.auth import router as auth_router
from app.api.command_center import router as command_center_router
from app.api.health import router as health_router
from app.api.intelligence import router as intelligence_router
from app.api.machines import router as machines_router
from app.api.manufacturing_intel import router as mfg_intel_router
from app.api.operations_intel import router as ops_router
from app.api.ops_recovery import router as ops_recovery_router
from app.api.work_orders import router as work_orders_router

api_v1_router = APIRouter()
api_v1_router.include_router(health_router)
api_v1_router.include_router(auth_router)
api_v1_router.include_router(machines_router)
api_v1_router.include_router(work_orders_router)
api_v1_router.include_router(analytics_router)
api_v1_router.include_router(command_center_router)
api_v1_router.include_router(mfg_intel_router)
api_v1_router.include_router(intelligence_router)
api_v1_router.include_router(ops_router)
api_v1_router.include_router(ops_recovery_router)
api_v1_router.include_router(ai_router)
