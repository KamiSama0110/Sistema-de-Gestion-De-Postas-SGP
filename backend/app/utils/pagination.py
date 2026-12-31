from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession


async def contar(db: AsyncSession, query) -> int:
    """Cuenta filas de una consulta sin modificarla."""
    total = (await db.execute(select(func.count()).select_from(query.subquery()))).scalar()
    return total or 0


def paginar(query, *, page: int, size: int):
    """Aplica offset/limit según página (1-based) y tamaño."""
    return query.offset((page - 1) * size).limit(size)
