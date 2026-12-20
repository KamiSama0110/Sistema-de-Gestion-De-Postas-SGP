import logging
from urllib.parse import quote_plus

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)

_CONTRASENAS_DEMO = {
    "admin",
    "admin1234",
    "admin12345",
    "password",
    "12345678",
    "sgp_password",
    "cambiar",
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", case_sensitive=True)

    # Base
    APP_NAME: str = "Sistema de Gestión de Postas"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False

    # Base de datos
    DATABASE_URL: str = ""

    DB_HOST: str = "localhost"
    DB_PORT: int = 5432
    DB_NAME: str = "sgp_db"
    DB_USER: str = "sgp_user"
    DB_PASSWORD: str = "sgp_password"

    @property
    def DATABASE_URL_RESOLVED(self) -> str:
        if self.DATABASE_URL:
            url = self.DATABASE_URL
            for prefijo in ("postgres://", "postgresql://"):
                if url.startswith(prefijo):
                    url = "postgresql+asyncpg://" + url[len(prefijo) :]
                    break
            return url.replace("sslmode=", "ssl=")
        user = quote_plus(self.DB_USER)
        password = quote_plus(self.DB_PASSWORD)
        return f"postgresql+asyncpg://{user}:{password}@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"

    # Seguridad
    SECRET_KEY: str = Field(..., min_length=32)
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    ADMIN_USERNAME: str
    ADMIN_PASSWORD: str = Field(..., min_length=8)

    # CORS (lista separada por comas)
    CORS_ORIGINS: str = "http://localhost:5173"

    # Rate limiting: "remote_address" o "x_forwarded_for" (detrás de proxy confiable)
    RATE_LIMIT_KEY_FUNC: str = "remote_address"

    # Seed (para despliegues demo en Render)
    SEED_DB: bool = False

    # Panel del cuadro
    MAX_GUARDIAS_CUADRO_POR_MES: int = 1

    @model_validator(mode="after")
    def _rechazar_contrasena_demo_admin(self):
        if self.ADMIN_PASSWORD.strip().lower() in _CONTRASENAS_DEMO:
            mensaje = (
                "La contraseña del administrador no puede ser una contraseña de "
                "demostración. Configura una contraseña segura en ADMIN_PASSWORD."
            )
            if self.DEBUG:
                logger.warning(mensaje)
            else:
                raise ValueError(mensaje)
        return self


settings = Settings()
