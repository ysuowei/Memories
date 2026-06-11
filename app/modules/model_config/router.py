"""模型配置 HTTP 路由（管理员权限）。

接口：
  GET    /admin/model-configs                # 列表（分组返回 + 计数）
  POST   /admin/model-configs                # 新建
  GET    /admin/model-configs/{id}           # 详情（api_key 始终脱敏）
  PUT    /admin/model-configs/{id}           # 更新
  DELETE /admin/model-configs/{id}           # 删除（激活记录禁止删除）
  POST   /admin/model-configs/{id}/activate  # 激活
  POST   /admin/model-configs/test-connection# 连通性测试

api_key 全程不在响应中明文出现（创建/更新返回值同样脱敏）。
"""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends

from app.modules.auth.dependencies import get_current_admin
from app.modules.model_config import service
from app.modules.model_config.schemas import (
    ModelConfigCreate,
    ModelConfigListResponse,
    ModelConfigResponse,
    ModelConfigUpdate,
    TestConnectionRequest,
    TestConnectionResponse,
)

router = APIRouter()


@router.get("", response_model=ModelConfigListResponse)
def list_all(_: dict = Depends(get_current_admin)) -> ModelConfigListResponse:
    return service.list_configs()


@router.post("", response_model=ModelConfigResponse, status_code=201)
def create(
    req: ModelConfigCreate,
    _: dict = Depends(get_current_admin),
) -> ModelConfigResponse:
    return service.create_config(req)


# ── 固定路径在前 ─────────────────────────────────────────


@router.post("/test-connection", response_model=TestConnectionResponse)
def test_connection(
    req: TestConnectionRequest,
    _: dict = Depends(get_current_admin),
) -> TestConnectionResponse:
    return service.test_connection(req)


# ── 动态路径 ─────────────────────────────────────────────


@router.get("/{config_id}", response_model=ModelConfigResponse)
def get_one(
    config_id: UUID,
    _: dict = Depends(get_current_admin),
) -> ModelConfigResponse:
    return service.get_config(config_id)


@router.put("/{config_id}", response_model=ModelConfigResponse)
def update(
    config_id: UUID,
    req: ModelConfigUpdate,
    _: dict = Depends(get_current_admin),
) -> ModelConfigResponse:
    return service.update_config(config_id, req)


@router.delete("/{config_id}")
def delete(
    config_id: UUID,
    _: dict = Depends(get_current_admin),
) -> dict:
    service.delete_config(config_id)
    return {"message": "deleted"}


@router.post("/{config_id}/activate", response_model=ModelConfigResponse)
def activate(
    config_id: UUID,
    _: dict = Depends(get_current_admin),
) -> ModelConfigResponse:
    return service.activate_config(config_id)
