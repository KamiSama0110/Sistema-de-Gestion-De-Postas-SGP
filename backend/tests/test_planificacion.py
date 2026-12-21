from datetime import date

from app.utils.planificacion import asignar_por_grupo
from app.models.enums import SexoEnum
from app.services.generacion_cuadros_service import generar_asignaciones


def test_asignar_por_grupo_respeta_compatibilidad_historial_y_bloqueo():
    slots = [
        {"fecha": date(2026, 5, 1), "grupo": "A", "prioridad": True},   # vie
        {"fecha": date(2026, 5, 4), "grupo": "A", "prioridad": False},  # lun
        {"fecha": date(2026, 5, 5), "grupo": "A", "prioridad": False},
    ]
    candidatos = [
        {"id": 1, "grupo": "A", "bloqueado_prioridad": True},
        {"id": 2, "grupo": "A", "bloqueado_prioridad": False},
    ]
    historial = {1: date(2026, 1, 1), 2: None}  # id 2 sin historial va primero

    asignaciones, advertencias = asignar_por_grupo(
        slots,
        candidatos,
        id_key="id",
        grupo_slot="grupo",
        compatible=lambda c, s: c["grupo"] == s["grupo"],
        prioridad_slot=lambda s: s["prioridad"],
        bloqueado=lambda c, s: s["prioridad"] and c["bloqueado_prioridad"],
        historial=historial,
        semilla=1,
    )

    assert advertencias == []
    # slot prioritario (vie) no puede tomar id 1 por bloqueo; toma id 2 (además es el de más antigüedad sin historial)
    # seleccion espaciada (k=2 de 3) elige 05-01 y 05-05; prioridad primero
    assert asignaciones == [
        {"id": 2, "fecha": date(2026, 5, 1), "grupo": "A"},
        {"id": 1, "fecha": date(2026, 5, 5), "grupo": "A"},
    ]


def test_asignar_por_grupo_reporta_grupo_sin_candidatos():
    slots = [{"fecha": date(2026, 5, 1), "grupo": "B", "prioridad": False}]
    asignaciones, advertencias = asignar_por_grupo(
        slots,
        [],
        id_key="id",
        grupo_slot="grupo",
        compatible=lambda c, s: c["grupo"] == s["grupo"],
        prioridad_slot=lambda s: s["prioridad"],
        historial={},
    )
    assert asignaciones == []
    assert advertencias == ["B"]


def test_generar_asignaciones_cuadros_mantiene_reglas_actuales():
    cuadros = [
        {"cuadro_id": 1, "sexo": SexoEnum.masculino, "sin_guardia_vie_dom": True},
        {"cuadro_id": 2, "sexo": SexoEnum.masculino, "sin_guardia_vie_dom": False},
    ]
    slots = [
        {"fecha": date(2026, 5, 1), "franja_id": 10, "franja_nombre": "Diurna", "sexo_permitido": SexoEnum.masculino, "es_finde": True},
        {"fecha": date(2026, 5, 4), "franja_id": 10, "franja_nombre": "Diurna", "sexo_permitido": SexoEnum.masculino, "es_finde": False},
        {"fecha": date(2026, 5, 5), "franja_id": 10, "franja_nombre": "Diurna", "sexo_permitido": SexoEnum.masculino, "es_finde": False},
    ]
    asignaciones, advertencias = generar_asignaciones(cuadros, slots, historial={1: date(2026,1,1), 2: None}, semilla=1)
    assert advertencias == []
    assert asignaciones == [
        {"fecha": date(2026, 5, 1), "franja_id": 10, "cuadro_id": 2},
        {"fecha": date(2026, 5, 5), "franja_id": 10, "cuadro_id": 1},
    ]
