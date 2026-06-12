"""model_config 请求/响应 Schema。

api_key 加解密在 service 层完成，schema 只暴露：
- 创建/更新：plain 形式 api_key（请求体）
- 列表/详情：脱敏形式 api_key_masked（响应体）
"""
from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


ProviderType = Literal["llm", "embedding", "reranker"]
ApiType = Literal["openai", "anthropic"]


class ModelConfigCreate(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    provider_type: ProviderType
    api_type: ApiType = "openai"
    name: str = Field(..., min_length=1, max_length=64)
    base_url: str = Field(..., min_length=1)
    api_key: str = Field(..., min_length=1)
    model_name: str = Field(..., min_length=1)
    is_active: bool = False
    enabled: bool = True
    remark: str | None = None


class ModelConfigUpdate(BaseModel):
    """局部更新；api_key 留空表示不变（不会被覆写为空串）。"""

    model_config = ConfigDict(protected_namespaces=())

    name: str | None = Field(None, min_length=1, max_length=64)
    api_type: ApiType | None = None
    base_url: str | None = Field(None, min_length=1)
    api_key: str | None = None  # 空串/None 都视为不更新
    model_name: str | None = Field(None, min_length=1)
    enabled: bool | None = None
    remark: str | None = None


class ModelConfigResponse(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    id: UUID
    provider_type: ProviderType
    api_type: ApiType
    name: str
    base_url: str
    api_key_masked: str
    model_name: str
    is_active: bool
    enabled: bool
    remark: str | None = None
    created_at: datetime
    updated_at: datetime


class ModelConfigListResponse(BaseModel):
    items: list[ModelConfigResponse]
    counts: dict[str, int] = Field(default_factory=dict)


class TestConnectionRequest(BaseModel):
    """测试连接：可指定 config_id 或临时填写 base_url/api_key/model_name 测试。"""

    model_config = ConfigDict(protected_namespaces=())

    config_id: UUID | None = None
    provider_type: ProviderType | None = None
    api_type: ApiType | None = None
    base_url: str | None = None
    api_key: str | None = None
    model_name: str | None = None


class TestConnectionResponse(BaseModel):
    ok: bool
    latency_ms: int | None = None
    message: str | None = None
