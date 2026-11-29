from datetime import date

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.asp import ASP
from app.models.enums import AmbitoCargoEnum, EstadoASPEnum, EstadoGuardiaEnum
from app.models.guardia import Guardia
from app.models.posta import Posta, TurnoPosta
from app.schemas.asp import ASPCambiarEstado, ASPCreate, ASPUpdate
from app.utils.sql import _escape_like

TRANSICIONES_ASP = {
    "activo": {"baja_temporal", "baja_definitiva", "suspendido"},
    "suspendido": {"activo"},
    "baja_temporal": {"activo"},
    "baja_definitiva": set(),
}


def validar_relacion_fechas_asp(fecha_nacimiento, fecha_ingreso) -> None:
    if fecha_nacimiento and fecha_ingreso:
        try:
            minimo_ingreso = fecha_nacimiento.replace(year=fecha_nacimiento.year + 18)
        except ValueError:
            minimo_ingreso = fecha_nacimiento.replace(
                year=fecha_nacimiento.year + 18,
                month=2,
                day=28,
            )
        if fecha_ingreso < minimo_ingreso:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="La fecha de ingreso debe ser al menos 18 anos despues del nacimiento",
            )


async def get_asp_by_id(db: AsyncSession, asp_id: int) -> ASP:
    result = await db.execute(
        select(ASP).options(selectinload(ASP.cargo)).where(ASP.id == asp_id)
    )
    asp = result.scalar_one_or_none()
    if not asp:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"ASP con id {asp_id} no encontrado",
        )
    return asp


async def get_asp_by_ci(db: AsyncSession, ci: str) -> ASP | None:
    result = await db.execute(select(ASP).where(ASP.ci == ci))
    return result.scalar_one_or_none()


async def listar_asp(
    db: AsyncSession,
    page: int = 1,
    size: int = 20,
    estado: EstadoASPEnum | None = None,
    buscar: str | None = None,
) -> dict:
    query = select(ASP)

    if estado:
        query = query.where(ASP.estado == estado)
    if buscar:
        escaped = _escape_like(buscar)
        query = query.where(
            ASP.nombre.ilike(f"%{escaped}%")
            | ASP.apellidos.ilike(f"%{escaped}%")
            | ASP.ci.ilike(f"%{escaped}%")
        )

    total_result = await db.execute(select(func.count()).select_from(query.subquery()))
    total = total_result.scalar()

    query = query.offset((page - 1) * size).limit(size)
    result = await db.execute(query)
    items = result.scalars().all()

    return {"total": total, "page": page, "size": size, "items": items}


async def crear_asp(db: AsyncSession, datos: ASPCreate) -> ASP:
    existente = await get_asp_by_ci(db, datos.ci)
    if existente:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Ya existe un ASP con el CI {datos.ci}",
        )

    from app.models.cargo import Cargo

    cargo_result = await db.execute(
        select(Cargo).where(
            Cargo.id == datos.cargo_id,
            Cargo.activo == True,
            Cargo.ambito.in_(
                (AmbitoCargoEnum.asp.value, AmbitoCargoEnum.ambos.value)
            ),
        )
    )
    if not cargo_result.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El cargo especificado no existe o está inactivo",
        )

    asp = ASP(**datos.model_dump())
    db.add(asp)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Ya existe un ASP con el CI {datos.ci}",
        )
    await db.refresh(asp)
    return asp


async def actualizar_asp(db: AsyncSession, asp_id: int, datos: ASPUpdate) -> ASP:
    asp = await get_asp_by_id(db, asp_id)

    update_data = datos.model_dump(exclude_unset=True)

    if "ci" in update_data and update_data["ci"] != asp.ci:
        existente = await get_asp_by_ci(db, update_data["ci"])
        if existente and existente.id != asp_id:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Ya existe un ASP con el CI {update_data['ci']}",
            )

    for campo, valor in update_data.items():
        setattr(asp, campo, valor)

    validar_relacion_fechas_asp(asp.fecha_nacimiento, asp.fecha_ingreso)

    ci_actual = asp.ci
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Ya existe un ASP con el CI {ci_actual}",
        )
    await db.refresh(asp)
    return asp


async def cambiar_estado_asp(
    db: AsyncSession, asp_id: int, datos: ASPCambiarEstado
) -> ASP:
    asp = await get_asp_by_id(db, asp_id)

    transiciones_permitidas = TRANSICIONES_ASP.get(asp.estado.value, set())
    if datos.estado.value not in transiciones_permitidas:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"No se puede transicionar de '{asp.estado.value}' a '{datos.estado.value}'",
        )

    guardias_afectadas: list[dict] = []
    if datos.estado in (
        EstadoASPEnum.suspendido,
        EstadoASPEnum.baja_temporal,
        EstadoASPEnum.baja_definitiva,
    ):
        resultado = await db.execute(
            select(
                Guardia.id,
                Guardia.fecha,
                TurnoPosta.nombre,
                Posta.nombre,
            )
            .join(TurnoPosta, Guardia.turno_posta_id == TurnoPosta.id)
            .join(Posta, TurnoPosta.posta_id == Posta.id)
            .where(
                Guardia.asp_id == asp.id,
                Guardia.estado == EstadoGuardiaEnum.planificada,
                Guardia.fecha >= date.today(),
            )
            .order_by(Guardia.fecha, TurnoPosta.nombre)
        )
        guardias_afectadas = [
            {
                "guardia_id": fila[0],
                "fecha": fila[1],
                "turno_nombre": fila[2],
                "posta_nombre": fila[3],
            }
            for fila in resultado.all()
        ]

    asp.estado = datos.estado
    if datos.observacion:
        asp.observaciones = (
            f"{asp.observaciones}\n{datos.observacion}"
            if asp.observaciones
            else datos.observacion
        )
    await db.commit()
    await db.refresh(asp)
    asp.guardias_afectadas = guardias_afectadas
    return asp
