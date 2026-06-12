"""model_config 数据访问层。

只接受/返回原始 dict / Row；密文字段不在此层解密，由 service 层按需解密。
"""
from __future__ import annotations

import uuid
from typing import Any
from uuid import UUID

from sqlalchemy import and_, delete, desc, func, insert, select, update
from sqlalchemy.engine import Row

from app.shared import db
from app.modules.model_config.models import model_configs


PROVIDER_TYPES = ("llm", "embedding", "reranker")


def list_all() -> list[dict[str, Any]]:
    engine = db.get_engine()
    with engine.connect() as conn:
        rows = conn.execute(
            select(model_configs).order_by(
                model_configs.c.provider_type, desc(model_configs.c.is_active),
                model_configs.c.created_at,
            )
        ).all()
    return [dict(r._mapping) for r in rows]


def list_by_type(provider_type: str, *, only_enabled: bool = False) -> list[dict[str, Any]]:
    engine = db.get_engine()
    stmt = select(model_configs).where(model_configs.c.provider_type == provider_type)
    if only_enabled:
        stmt = stmt.where(model_configs.c.enabled.is_(True))
    stmt = stmt.order_by(desc(model_configs.c.is_active), model_configs.c.created_at)
    with engine.connect() as conn:
        rows = conn.execute(stmt).all()
    return [dict(r._mapping) for r in rows]


def get_enabled_by_model_name(provider_type: str, model_name: str) -> list[dict[str, Any]]:
    """查找指定 provider_type 下 model_name 匹配且 enabled 的配置，active 优先。"""
    engine = db.get_engine()
    stmt = (
        select(model_configs)
        .where(
            and_(
                model_configs.c.provider_type == provider_type,
                model_configs.c.model_name == model_name,
                model_configs.c.enabled.is_(True),
            )
        )
        .order_by(desc(model_configs.c.is_active), model_configs.c.created_at)
    )
    with engine.connect() as conn:
        rows = conn.execute(stmt).all()
    return [dict(r._mapping) for r in rows]


def get(config_id: UUID) -> dict[str, Any] | None:
    engine = db.get_engine()
    with engine.connect() as conn:
        row: Row | None = conn.execute(
            select(model_configs).where(model_configs.c.id == config_id)
        ).one_or_none()
    return dict(row._mapping) if row is not None else None


def get_active(provider_type: str) -> dict[str, Any] | None:
    engine = db.get_engine()
    with engine.connect() as conn:
        row: Row | None = conn.execute(
            select(model_configs).where(
                and_(
                    model_configs.c.provider_type == provider_type,
                    model_configs.c.is_active.is_(True),
                )
            )
        ).one_or_none()
    return dict(row._mapping) if row is not None else None


def get_by_name(provider_type: str, name: str) -> dict[str, Any] | None:
    engine = db.get_engine()
    with engine.connect() as conn:
        row: Row | None = conn.execute(
            select(model_configs).where(
                and_(
                    model_configs.c.provider_type == provider_type,
                    model_configs.c.name == name,
                )
            )
        ).one_or_none()
    return dict(row._mapping) if row is not None else None


def create(
    *,
    provider_type: str,
    name: str,
    base_url: str,
    api_key_encrypted: str,
    model_name: str,
    api_type: str = "openai",
    is_active: bool = False,
    enabled: bool = True,
    remark: str | None = None,
) -> dict[str, Any]:
    new_id = uuid.uuid4()
    engine = db.get_engine()
    with engine.begin() as conn:
        # 若设为激活：先把同类型其他记录的 is_active 置 false（满足部分唯一索引）
        if is_active:
            conn.execute(
                update(model_configs)
                .where(model_configs.c.provider_type == provider_type)
                .values(is_active=False)
            )
        conn.execute(
            insert(model_configs).values(
                id=new_id,
                provider_type=provider_type,
                api_type=api_type,
                name=name,
                base_url=base_url,
                api_key_encrypted=api_key_encrypted,
                model_name=model_name,
                is_active=is_active,
                enabled=enabled,
                remark=remark,
            )
        )
        row = conn.execute(
            select(model_configs).where(model_configs.c.id == new_id)
        ).one()
    return dict(row._mapping)


def update_fields(
    config_id: UUID,
    *,
    name: str | None = None,
    api_type: str | None = None,
    base_url: str | None = None,
    api_key_encrypted: str | None = None,
    model_name: str | None = None,
    enabled: bool | None = None,
    remark: str | None = None,
) -> dict[str, Any] | None:
    """局部更新（is_active 不在此处修改，请用 set_active）。"""
    values: dict[str, Any] = {}
    if name is not None:
        values["name"] = name
    if api_type is not None:
        values["api_type"] = api_type
    if base_url is not None:
        values["base_url"] = base_url
    if api_key_encrypted is not None:
        values["api_key_encrypted"] = api_key_encrypted
    if model_name is not None:
        values["model_name"] = model_name
    if enabled is not None:
        values["enabled"] = enabled
    if remark is not None:
        values["remark"] = remark
    if not values:
        return get(config_id)
    values["updated_at"] = func.now()

    engine = db.get_engine()
    with engine.begin() as conn:
        result = conn.execute(
            update(model_configs).where(model_configs.c.id == config_id).values(**values)
        )
        if result.rowcount == 0:
            return None
        row = conn.execute(
            select(model_configs).where(model_configs.c.id == config_id)
        ).one()
    return dict(row._mapping)


def set_active(config_id: UUID) -> dict[str, Any] | None:
    """激活指定记录：同 provider_type 下其他记录 is_active 置 false。"""
    engine = db.get_engine()
    with engine.begin() as conn:
        target = conn.execute(
            select(model_configs).where(model_configs.c.id == config_id)
        ).one_or_none()
        if target is None:
            return None
        target_dict = dict(target._mapping)
        # 先全部置 false，再激活当前
        conn.execute(
            update(model_configs)
            .where(model_configs.c.provider_type == target_dict["provider_type"])
            .values(is_active=False)
        )
        conn.execute(
            update(model_configs)
            .where(model_configs.c.id == config_id)
            .values(is_active=True, updated_at=func.now())
        )
        row = conn.execute(
            select(model_configs).where(model_configs.c.id == config_id)
        ).one()
    return dict(row._mapping)


def remove(config_id: UUID) -> bool:
    engine = db.get_engine()
    with engine.begin() as conn:
        result = conn.execute(delete(model_configs).where(model_configs.c.id == config_id))
    return result.rowcount > 0


def count_by_type() -> dict[str, int]:
    engine = db.get_engine()
    with engine.connect() as conn:
        rows = conn.execute(
            select(model_configs.c.provider_type, func.count())
            .group_by(model_configs.c.provider_type)
        ).all()
    return {row[0]: row[1] for row in rows}
