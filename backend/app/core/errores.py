"""Manejadores de errores con mensajes en español.

FastAPI, Starlette, Pydantic y slowapi devuelven sus mensajes por defecto en
inglés ("Field required", "Not Found", "Rate limit exceeded"...). Como esos
textos llegan tal cual a la interfaz, aquí se traducen manteniendo la misma
forma de respuesta (``detail`` como texto o como lista de errores con
``loc``/``msg``/``type``), para no romper el manejo del frontend.
"""
from fastapi import Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from starlette.exceptions import HTTPException as StarletteHTTPException


# Mensajes por tipo de error de Pydantic v2. Los marcadores {x} se rellenan
# con los valores de ``ctx`` que trae cada error.
_MENSAJES_VALIDACION = {
    "missing": "Este campo es obligatorio",
    "extra_forbidden": "Campo no permitido",
    "string_type": "Debe ser un texto",
    "string_too_short": "Debe tener al menos {min_length} caracteres",
    "string_too_long": "Debe tener como máximo {max_length} caracteres",
    "string_pattern_mismatch": "El formato no es válido",
    "int_type": "Debe ser un número entero",
    "int_parsing": "Debe ser un número entero",
    "int_from_float": "Debe ser un número entero",
    "float_type": "Debe ser un número",
    "float_parsing": "Debe ser un número",
    "decimal_parsing": "Debe ser un número",
    "bool_type": "Debe ser verdadero o falso",
    "bool_parsing": "Debe ser verdadero o falso",
    "greater_than": "Debe ser mayor que {gt}",
    "greater_than_equal": "Debe ser mayor o igual que {ge}",
    "less_than": "Debe ser menor que {lt}",
    "less_than_equal": "Debe ser menor o igual que {le}",
    "multiple_of": "Debe ser múltiplo de {multiple_of}",
    "too_short": "Debe tener al menos {min_length} elementos",
    "too_long": "Debe tener como máximo {max_length} elementos",
    "list_type": "Debe ser una lista",
    "dict_type": "Debe ser un objeto",
    "model_type": "Datos no válidos",
    "model_attributes_type": "Datos no válidos",
    "enum": "Valor no válido. Opciones: {expected}",
    "literal_error": "Valor no válido. Opciones: {expected}",
    "date_type": "Debe ser una fecha",
    "date_parsing": "Fecha no válida (formato AAAA-MM-DD)",
    "date_from_datetime_parsing": "Fecha no válida (formato AAAA-MM-DD)",
    "date_from_datetime_inexact": "La fecha no debe incluir hora",
    "datetime_type": "Debe ser una fecha y hora",
    "datetime_parsing": "Fecha y hora no válidas",
    "datetime_from_date_parsing": "Fecha y hora no válidas",
    "time_type": "Debe ser una hora",
    "time_parsing": "Hora no válida (formato HH:MM)",
    "uuid_parsing": "Identificador no válido",
    "uuid_type": "Identificador no válido",
    "json_invalid": "El cuerpo de la solicitud no es un JSON válido",
    "json_type": "El cuerpo de la solicitud no es un JSON válido",
    "url_parsing": "URL no válida",
    "url_type": "URL no válida",
    "value_error": "Valor no válido",
    "assertion_error": "Valor no válido",
}

# Detalles por defecto de Starlette/FastAPI (en inglés) para errores HTTP.
_MENSAJES_HTTP = {
    "Not Found": "Recurso no encontrado",
    "Method Not Allowed": "Método no permitido",
    "Not authenticated": "No ha iniciado sesión",
    "Unauthorized": "No ha iniciado sesión",
    "Forbidden": "No tiene permiso para realizar esta acción",
    "Bad Request": "Solicitud no válida",
    "Internal Server Error": "Error interno del servidor",
    "Unprocessable Entity": "Datos no válidos",
    "Unprocessable Content": "Datos no válidos",
    "Too Many Requests": "Demasiadas solicitudes. Espere un momento e intente de nuevo",
    "Request Entity Too Large": "La solicitud es demasiado grande",
    "Content Too Large": "La solicitud es demasiado grande",
    "Invalid authentication credentials": "Credenciales de sesión no válidas",
}


def _formatear(plantilla: str, ctx: dict) -> str:
    valores = dict(ctx or {})
    if "expected" in valores and isinstance(valores["expected"], str):
        # Pydantic usa "'a', 'b' or 'c'"; se deja en español.
        valores["expected"] = valores["expected"].replace(" or ", " o ")
    try:
        return plantilla.format(**valores)
    except (KeyError, IndexError, ValueError):
        return plantilla.split(".")[0]


def traducir_error_validacion(error: dict) -> str:
    tipo = error.get("type", "")
    msg = error.get("msg", "") or ""
    ctx = error.get("ctx") or {}
    # Los validadores propios ya escriben su mensaje en español:
    # Pydantic solo les antepone "Value error, " / "Assertion failed, ".
    if tipo in ("value_error", "assertion_error"):
        for prefijo in ("Value error, ", "Assertion failed, "):
            if msg.startswith(prefijo):
                return msg[len(prefijo):]
        if isinstance(ctx.get("error"), str) and ctx["error"]:
            return ctx["error"]
        return msg or _MENSAJES_VALIDACION[tipo]
    plantilla = _MENSAJES_VALIDACION.get(tipo)
    if plantilla:
        return _formatear(plantilla, ctx)
    return "Valor no válido"


async def manejar_error_validacion(request: Request, exc: RequestValidationError) -> JSONResponse:
    errores = []
    for e in exc.errors():
        errores.append(
            {
                "loc": list(e.get("loc", [])),
                "msg": traducir_error_validacion(e),
                "type": e.get("type"),
            }
        )
    return JSONResponse(
        status_code=422,
        content=jsonable_encoder({"detail": errores}),
    )


async def manejar_error_http(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    detalle = exc.detail
    if isinstance(detalle, str):
        detalle = _MENSAJES_HTTP.get(detalle, detalle)
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": detalle},
        headers=getattr(exc, "headers", None),
    )


async def manejar_limite_solicitudes(request: Request, exc: RateLimitExceeded) -> JSONResponse:
    respuesta = JSONResponse(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        content={"detail": "Demasiados intentos. Espere un momento e intente de nuevo"},
    )
    limiter = getattr(request.app.state, "limiter", None)
    vista = getattr(request.state, "view_rate_limit", None)
    if limiter is not None and vista is not None:
        respuesta = limiter._inject_headers(respuesta, vista)
    return respuesta
