from slowapi import Limiter
from slowapi.util import get_remote_address

from app.core.config import settings


def obtener_clave_limite(request):
    """Clave usada por el rate limiter (configurable para despliegues tras proxy)."""
    estrategia = getattr(settings, "RATE_LIMIT_KEY_FUNC", "remote_address")
    if estrategia == "x_forwarded_for":
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return get_remote_address(request)


limiter = Limiter(key_func=obtener_clave_limite)
