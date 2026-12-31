from datetime import datetime
from sqlalchemy import String, Boolean, DateTime, ForeignKey, CheckConstraint, Integer
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func
from app.core.database import Base


class Usuario(Base):
    __tablename__ = "usuario"

    __table_args__ = (
        CheckConstraint(
            "(rol = 'cuadro' AND cuadro_id IS NOT NULL) OR "
            "(rol = 'admin' AND cuadro_id IS NULL)",
            name="ck_usuario_rol_cuadro",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(200), nullable=False)
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    rol: Mapped[str] = mapped_column(String(20), nullable=False, default="admin", server_default="admin")
    cuadro_id: Mapped[int | None] = mapped_column(ForeignKey("cuadro.id"), nullable=True, unique=True)
    creado_en: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    ultimo_acceso: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    sesion_version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )

    cuadro = relationship("Cuadro", back_populates="usuario", foreign_keys=[cuadro_id])

    def puede_autenticarse(self) -> bool:
        """Un usuario solamente puede entrar si está activo y su cuadro también."""
        if not self.activo:
            return False
        if self.rol == "cuadro":
            return self.cuadro is not None and self.cuadro.activo
        return True
