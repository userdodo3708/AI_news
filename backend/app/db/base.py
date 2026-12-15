"""SQLAlchemy 声明基类与通用列类型。"""

from __future__ import annotations

from sqlalchemy import MetaData, cast, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import DateTime, UserDefinedType

EMBEDDING_DIM = 1024  # 与 schema.sql 中所有 vector(1024) 一致；换模型时同步修改并重建索引（Q3）

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class _VectorCast(UserDefinedType):
    """用于 CAST(:param AS vector) 的无维度 vector 类型。"""

    cache_ok = True

    def get_col_spec(self, **_: object) -> str:
        return "vector"


_VECTOR_CAST = _VectorCast()


class Vector(UserDefinedType):
    """pgvector 的 vector(dim) 类型（不依赖 pgvector-python 包）。

    - 写入：Python list[float] → 文本字面量 '[0.1,0.2,...]'，并通过 CAST(:p AS vector) 绑定
    - 读取：pgvector 文本格式解析回 list[float]
    """

    cache_ok = True

    def __init__(self, dim: int = EMBEDDING_DIM) -> None:
        self.dim = dim

    def get_col_spec(self, **_: object) -> str:
        return f"vector({self.dim})"

    def bind_processor(self, dialect):  # noqa: ANN001, ARG002
        def process(value):  # noqa: ANN001
            if value is None:
                return None
            if isinstance(value, str):
                return value
            return "[" + ",".join(f"{float(x):.7g}" for x in value) + "]"

        return process

    def bind_expression(self, bindvalue):  # noqa: ANN001
        return cast(bindvalue, _VECTOR_CAST)

    def result_processor(self, dialect, coltype):  # noqa: ANN001, ARG002
        def process(value):  # noqa: ANN001
            if value is None or not isinstance(value, str):
                return value
            body = value.strip().strip("[]")
            if not body:
                return []
            return [float(x) for x in body.split(",")]

        return process


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class TimestampMixin:
    created_at: Mapped[str] = mapped_column(DateTime(timezone=True), server_default=func.now())
