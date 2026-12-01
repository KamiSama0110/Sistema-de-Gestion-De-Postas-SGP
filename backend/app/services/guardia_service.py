from datetime import date, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import and_, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.asp import ASP
from app.models.enums import EstadoGuardiaEnum, TipoNovedadEnum
from app.models.guardia import Guardia, Novedad
from app.models.posta import Posta, TurnoPosta
from app.schemas.guardia import (
    CancelarGuardiaRequest,
    ConfirmarLlegadaRequest,
    FinalizarGuardiaRequest,
    GuardiaCreate,
    GuardiaUpdate,
    MarcarAusenteRequest,
    NovedadCreate,
)
from app.services.posta_service import get_turno_by_id
from app.utils.cierre import condicion_asp_sin_cerrar


def strip_timezone(dt: datetime) -> datetime:
    if dt and dt.tzinfo is not None:
        return dt.replace(tzinfo=None)
    return dt


def calcular_tardanza(
    turno: TurnoPosta,
    hora_llegada: datetime,
    fecha_guardia: date | None = None,
) -> int:
    hora_llegada = strip_timezone(hora_llegada)
    hora_inicio = datetime.combine(
        fecha_guardia or hora_llegada.date(), turno.hora_inicio
    )
    diferencia = (hora_llegada - hora_inicio).total_seconds() / 60
    return max(0, int(diferencia))


def construir_intervalo_turno(
    fecha_turno: date, turno: TurnoPosta
) -> tuple[datetime, datetime]:
    inicio = datetime.combine(fecha_turno, turno.hora_inicio)
    if turno.cruza_medianoche:
        fin = datetime.combine(fecha_turno + timedelta(days=1), turno.hora_fin)
    else:
        fin = datetime.combine(fecha_turno, turno.hora_fin)
    return inicio, fin


async def validar_conflictos_guardia(
    db: AsyncSession,
    asp_id: int,
    turno: TurnoPosta,
    fecha: date,
    excluir_id: int | None = None,
) -> None:
    exacta_query = select(Guardia.id).where(
        Guardia.asp_id == asp_id,
        Guardia.turno_posta_id == turno.id,
        Guardia.fecha == fecha,
    )
    if excluir_id is not None:
        exacta_query = exacta_query.where(Guardia.id != excluir_id)

    exacta_result = await db.execute(exacta_query)
    if exacta_result.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ya existe una guardia asignada con el mismo ASP, turno y fecha",
        )

    inicio_nuevo, fin_nuevo = construir_intervalo_turno(fecha, turno)
    query = (
        select(Guardia)
        .options(selectinload(Guardia.turno_posta))
        .where(
            and_(
                Guardia.asp_id == asp_id,
                Guardia.fecha == fecha,
                Guardia.estado != EstadoGuardiaEnum.cancelada,
                Guardia.turno_posta_id != turno.id,
            )
        )
    )
    if excluir_id is not None:
        query = query.where(Guardia.id != excluir_id)

    result = await db.execute(query)
    guardias_existentes = list(result.scalars().all())

    dia_anterior = fecha - timedelta(days=1)
    query_anterior = (
        select(Guardia)
        .options(selectinload(Guardia.turno_posta))
        .where(
            and_(
                Guardia.asp_id == asp_id,
                Guardia.fecha == dia_anterior,
                Guardia.estado != EstadoGuardiaEnum.cancelada,
                TurnoPosta.cruza_medianoche == True,
            )
        )
    )
    if excluir_id is not None:
        query_anterior = query_anterior.where(Guardia.id != excluir_id)
    result_anterior = await db.execute(query_anterior)
    guardias_existentes.extend(result_anterior.scalars().all())

    for guardia_existente in guardias_existentes:
        turno_existente = guardia_existente.turno_posta
        if not turno_existente:
            continue
        inicio_existente, fin_existente = construir_intervalo_turno(
            guardia_existente.fecha, turno_existente
        )
        if inicio_nuevo < fin_existente and inicio_existente < fin_nuevo:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="El ASP ya tiene una guardia asignada que se solapa en ese horario",
            )


async def get_guardia_by_id(db: AsyncSession, guardia_id: int) -> Guardia:
    result = await db.execute(
        select(Guardia)
        .options(
            selectinload(Guardia.novedades),
            selectinload(Guardia.turno_posta),
        )
        .where(Guardia.id == guardia_id)
    )
    guardia = result.scalar_one_or_none()
    if not guardia:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Guardia con id {guardia_id} no encontrada",
        )
    return guardia


async def listar_guardias(
    db: AsyncSession,
    page: int = 1,
    size: int = 10,
    fecha: date | None = None,
    estado: EstadoGuardiaEnum | None = None,
    asp_id: int | None = None,
    posta_id: int | None = None,
    sin_cerrar: bool = False,
) -> dict:
    query = select(Guardia).options(
        selectinload(Guardia.turno_posta),
    )
    if posta_id or sin_cerrar:
        query = query.join(TurnoPosta, TurnoPosta.id == Guardia.turno_posta_id)
    if sin_cerrar:
        query = query.where(condicion_asp_sin_cerrar())
    if fecha:
        query = query.where(Guardia.fecha == fecha)
    if estado:
        query = query.where(Guardia.estado == estado)
    if asp_id:
        query = query.where(Guardia.asp_id == asp_id)
    if posta_id:
        query = query.where(TurnoPosta.posta_id == posta_id)

    total_result = await db.execute(select(func.count()).select_from(query.subquery()))
    total = total_result.scalar()

    query = query.order_by(Guardia.fecha.desc(), Guardia.id.desc())
    query = query.offset((page - 1) * size).limit(size)
    result = await db.execute(query)
    guardias = result.scalars().all()

    data = []
    for guardia in guardias:
        tardanza = None
        if guardia.hora_inicio_real and guardia.turno_posta:
            tardanza = calcular_tardanza(
                guardia.turno_posta, guardia.hora_inicio_real, guardia.fecha
            )
        data.append(
            {
                "id": guardia.id,
                "asp_id": guardia.asp_id,
                "turno_posta_id": guardia.turno_posta_id,
                "fecha": guardia.fecha,
                "estado": guardia.estado,
                "hora_inicio_real": guardia.hora_inicio_real,
                "tardanza_minutos": tardanza,
            }
        )

    return {"total": total, "page": page, "size": size, "items": data}


async def crear_guardia(db: AsyncSession, datos: GuardiaCreate) -> Guardia:
    asp_result = await db.execute(select(ASP).where(ASP.id == datos.asp_id))
    asp = asp_result.scalar_one_or_none()
    if not asp:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"ASP con id {datos.asp_id} no encontrado",
        )
    if asp.estado.value != "activo":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El ASP no está activo",
        )

    if datos.fecha > date.today() + timedelta(days=366):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La fecha de la guardia no puede superar un año desde hoy",
        )

    turno = await get_turno_by_id(db, datos.turno_posta_id)
    if not turno.activo:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El turno seleccionado esta inactivo",
        )

    posta_result = await db.execute(
        select(Posta).where(Posta.id == turno.posta_id, Posta.activa == True)
    )
    if not posta_result.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La posta asociada no está activa",
        )

    await db.execute(
        select(TurnoPosta).where(TurnoPosta.id == turno.id).with_for_update()
    )

    # Todas las guardias ocupan cupo, incluidas canceladas y ausentes: son
    # estados definitivos (quedan para reportes) y no liberan el puesto.
    count_q = select(func.count()).where(
        Guardia.turno_posta_id == turno.id,
        Guardia.fecha == datos.fecha,
    )
    count_result = await db.execute(count_q)
    guardias_existentes = count_result.scalar() or 0
    if guardias_existentes >= turno.asp_requeridos:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"El turno ya tiene {guardias_existentes} guardias ese día "
            f"(máximo permitido: {turno.asp_requeridos}). "
            "Las guardias canceladas o ausentes también ocupan cupo",
        )

    await validar_conflictos_guardia(db, datos.asp_id, turno, datos.fecha)

    guardia = Guardia(**datos.model_dump())
    db.add(guardia)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ya existe una guardia asignada con el mismo ASP, turno y fecha",
        )
    return await get_guardia_by_id(db, guardia.id)


async def confirmar_llegada(
    db: AsyncSession, guardia_id: int, datos: ConfirmarLlegadaRequest
) -> Guardia:
    guardia = await get_guardia_by_id(db, guardia_id)

    if guardia.estado != EstadoGuardiaEnum.planificada:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"No se puede confirmar llegada de una guardia en estado {guardia.estado.value}",
        )

    hora_inicio_turno = guardia.turno_posta.hora_inicio
    fecha_inicio_dt = datetime.combine(guardia.fecha, hora_inicio_turno)
    diferencia = abs((datos.hora_llegada - fecha_inicio_dt).total_seconds() / 3600)
    if diferencia > 24:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La hora de llegada no puede diferir más de 24 horas del inicio de la guardia",
        )

    guardia.hora_inicio_real = strip_timezone(datos.hora_llegada)
    guardia.estado = EstadoGuardiaEnum.activa
    await db.commit()
    return await get_guardia_by_id(db, guardia_id)


async def registrar_novedad(
    db: AsyncSession, guardia_id: int, datos: NovedadCreate
) -> Novedad:
    guardia = await get_guardia_by_id(db, guardia_id)

    if guardia.estado != EstadoGuardiaEnum.activa:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Solo se pueden registrar novedades en guardias activas",
        )

    novedad = Novedad(guardia_id=guardia_id, **datos.model_dump())
    db.add(novedad)
    await db.commit()
    await db.refresh(novedad)
    return novedad


async def listar_novedades(
    db: AsyncSession, guardia_id: int, page: int = 1, size: int = 10
) -> dict:
    guardia = await get_guardia_by_id(db, guardia_id)
    if not guardia:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Guardia no encontrada",
        )

    query = select(Novedad).where(Novedad.guardia_id == guardia_id)

    total_q = select(func.count()).select_from(query.subquery())
    total = (await db.execute(total_q)).scalar() or 0

    result = await db.execute(
        query.order_by(Novedad.fecha_hora.desc()).offset((page - 1) * size).limit(size)
    )
    novedades = result.scalars().all()
    return {"total": total, "page": page, "size": size, "items": novedades}


async def finalizar_guardia(
    db: AsyncSession, guardia_id: int, datos: FinalizarGuardiaRequest
) -> Guardia:
    guardia = await get_guardia_by_id(db, guardia_id)

    if guardia.estado != EstadoGuardiaEnum.activa:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"No se puede finalizar una guardia en estado {guardia.estado.value}",
        )

    tiene_entrega = any(
        n.tipo == TipoNovedadEnum.entrega_recepcion for n in guardia.novedades
    )
    if not tiene_entrega:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Debe registrar la novedad de entrega-recepción antes de finalizar la guardia",
        )

    guardia.hora_fin_real = strip_timezone(datos.hora_fin_real)

    if guardia.hora_inicio_real and guardia.hora_fin_real <= guardia.hora_inicio_real:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La hora de fin debe ser posterior a la hora de inicio",
        )

    if (
        guardia.hora_inicio_real
        and guardia.hora_fin_real > guardia.hora_inicio_real + timedelta(hours=24)
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La hora de fin no puede ser más de 24 horas después del inicio",
        )

    guardia.estado = EstadoGuardiaEnum.finalizada
    if datos.observaciones:
        guardia.observaciones = datos.observaciones

    await db.commit()
    return await get_guardia_by_id(db, guardia_id)


async def marcar_ausente(
    db: AsyncSession, guardia_id: int, datos: MarcarAusenteRequest
) -> Guardia:
    guardia = await get_guardia_by_id(db, guardia_id)

    if guardia.estado != EstadoGuardiaEnum.planificada:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"No se puede marcar ausente una guardia en estado {guardia.estado.value}",
        )

    guardia.motivo_ausencia = (
        datos.motivo_ausencia.strip() if datos.motivo_ausencia else None
    )
    if datos.observaciones and datos.observaciones.strip():
        guardia.observaciones = datos.observaciones.strip()
    guardia.estado = EstadoGuardiaEnum.ausente

    await db.commit()
    return await get_guardia_by_id(db, guardia_id)


async def cancelar_guardia(
    db: AsyncSession, guardia_id: int, datos: CancelarGuardiaRequest
) -> Guardia:
    guardia = await get_guardia_by_id(db, guardia_id)

    if guardia.estado != EstadoGuardiaEnum.planificada:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"No se puede cancelar una guardia en estado {guardia.estado.value}",
        )

    motivo = datos.motivo.strip() if datos.motivo else None
    if motivo:
        guardia.observaciones = f"CANCELADA: {motivo}"
    if datos.observaciones and datos.observaciones.strip():
        base = guardia.observaciones or ""
        extra = datos.observaciones.strip()
        guardia.observaciones = f"{base}\n{extra}".strip()
    guardia.estado = EstadoGuardiaEnum.cancelada

    await db.commit()
    return await get_guardia_by_id(db, guardia_id)


async def actualizar_guardia(
    db: AsyncSession, guardia_id: int, datos: GuardiaUpdate
) -> Guardia:
    guardia = await get_guardia_by_id(db, guardia_id)

    if guardia.estado != EstadoGuardiaEnum.planificada:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"No se puede modificar una guardia en estado {guardia.estado.value}",
        )

    update_data = datos.model_dump(exclude_unset=True)

    if "asp_id" in update_data:
        asp_result = await db.execute(
            select(ASP).where(ASP.id == update_data["asp_id"])
        )
        asp = asp_result.scalar_one_or_none()
        if not asp or asp.estado.value != "activo":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="El ASP sustituto no existe o no está activo",
            )

    asp_nuevo = update_data.get("asp_id", guardia.asp_id)
    asp_original = guardia.asp_id
    if asp_nuevo != asp_original:
        turno = await get_turno_by_id(db, guardia.turno_posta_id)
        await validar_conflictos_guardia(
            db,
            asp_nuevo,
            turno,
            guardia.fecha,
            excluir_id=guardia.id,
        )

    motivo_enviado = "motivo_ausencia" in update_data

    for campo, valor in update_data.items():
        setattr(guardia, campo, valor)

    if motivo_enviado:
        guardia.estado = EstadoGuardiaEnum.ausente

    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ya existe una guardia asignada con el mismo ASP, turno y fecha",
        )
    return await get_guardia_by_id(db, guardia_id)


async def get_guardia_con_tardanza(db: AsyncSession, guardia_id: int) -> dict:
    guardia = await get_guardia_by_id(db, guardia_id)
    tardanza = None
    if guardia.hora_inicio_real and guardia.turno_posta:
        tardanza = calcular_tardanza(
            guardia.turno_posta, guardia.hora_inicio_real, guardia.fecha
        )

    data = {
        "id": guardia.id,
        "asp_id": guardia.asp_id,
        "turno_posta_id": guardia.turno_posta_id,
        "fecha": guardia.fecha,
        "estado": guardia.estado,
        "hora_inicio_real": guardia.hora_inicio_real,
        "hora_fin_real": guardia.hora_fin_real,
        "motivo_ausencia": guardia.motivo_ausencia,
        "observaciones": guardia.observaciones,
        "tardanza_minutos": tardanza,
        "novedades": guardia.novedades,
    }
    return data
