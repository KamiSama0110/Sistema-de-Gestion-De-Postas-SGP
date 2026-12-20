from fastapi import HTTPException, status
from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.asp import ASP
from app.models.cargo import Cargo
from app.models.cuadro import Cuadro
from app.models.enums import AmbitoCargoEnum, EstadoASPEnum
from app.schemas.cargo import CargoCreate, CargoUpdate
from app.utils.sql import _escape_like


def _nombre_normalizado(nombre: str) -> str:
    return nombre.strip().lower()


async def get_cargo_by_id(db: AsyncSession, cargo_id: int) -> Cargo:
    result = await db.execute(select(Cargo).where(Cargo.id == cargo_id))
    cargo = result.scalar_one_or_none()
    if not cargo:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Cargo con id {cargo_id} no encontrado",
        )
    return cargo


async def listar_cargos(
    db: AsyncSession,
    solo_activos: bool = True,
    page: int = 1,
    size: int = 10,
    buscar: str | None = None,
    ambito: AmbitoCargoEnum | None = None,
) -> dict:
    query = select(Cargo)
    if solo_activos:
        query = query.where(Cargo.activo)
    if ambito is not None:
        # Un cargo compartido debe aparecer en ambos selectores.
        query = query.where(
            or_(Cargo.ambito == ambito.value, Cargo.ambito == AmbitoCargoEnum.ambos.value)
        )
    if buscar:
        escaped = _escape_like(buscar)
        query = query.where(
            Cargo.nombre.ilike(f"%{escaped}%") | Cargo.descripcion.ilike(f"%{escaped}%")
        )

    total_q = select(func.count()).select_from(query.subquery())
    total = (await db.execute(total_q)).scalar() or 0

    result = await db.execute(
        query.order_by(Cargo.nombre).offset((page - 1) * size).limit(size)
    )
    cargos = result.scalars().all()
    return {"total": total, "page": page, "size": size, "items": cargos}


async def crear_cargo(db: AsyncSession, datos: CargoCreate) -> Cargo:
    existente = await db.execute(
        select(Cargo).where(
            func.lower(func.trim(Cargo.nombre)) == _nombre_normalizado(datos.nombre)
        )
    )
    if existente.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Ya existe un cargo con el nombre '{datos.nombre}'",
        )
    cargo = Cargo(**datos.model_dump())
    db.add(cargo)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Ya existe un cargo con el nombre '{datos.nombre}'",
        )
    await db.refresh(cargo)
    return cargo


async def actualizar_cargo(
    db: AsyncSession, cargo_id: int, datos: CargoUpdate
) -> Cargo:
    cargo = await get_cargo_by_id(db, cargo_id)
    update_data = datos.model_dump(exclude_unset=True)

    if "nombre" in update_data:
        existente = await db.execute(
            select(Cargo).where(
                func.lower(func.trim(Cargo.nombre))
                == _nombre_normalizado(update_data["nombre"]),
                Cargo.id != cargo_id,
            )
        )
        if existente.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Ya existe un cargo con el nombre '{update_data['nombre']}'",
            )

    nombre_nuevo = update_data.get("nombre")
    if nombre_nuevo and nombre_nuevo.strip() != cargo.nombre:
        # El texto legacy de los cuadros se mantiene sincronizado.
        await db.execute(
            update(Cuadro)
            .where(Cuadro.cargo_id == cargo.id)
            .values(cargo=nombre_nuevo.strip())
        )

    for campo, valor in update_data.items():
        setattr(cargo, campo, valor)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        nombre = update_data.get("nombre", cargo.nombre)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Ya existe un cargo con el nombre '{nombre}'",
        )
    await db.refresh(cargo)
    return cargo


async def cambiar_estado_cargo(db: AsyncSession, cargo_id: int, activo: bool) -> Cargo:
    cargo = await get_cargo_by_id(db, cargo_id)
    cargo.activo = activo

    asp_activos_afectados = 0
    cuadro_activos_afectados = 0
    if not activo:
        asp_activos_afectados = (
            await db.execute(
                select(func.count())
                .select_from(ASP)
                .where(
                    ASP.cargo_id == cargo.id,
                    ASP.estado == EstadoASPEnum.activo,
                )
            )
        ).scalar() or 0
        cuadro_activos_afectados = (
            await db.execute(
                select(func.count())
                .select_from(Cuadro)
                .where(
                    Cuadro.cargo_id == cargo.id,
                    Cuadro.activo.is_(True),
                )
            )
        ).scalar() or 0

    await db.commit()
    await db.refresh(cargo)
    cargo.asp_activos_afectados = asp_activos_afectados
    cargo.cuadro_activos_afectados = cuadro_activos_afectados
    return cargo
