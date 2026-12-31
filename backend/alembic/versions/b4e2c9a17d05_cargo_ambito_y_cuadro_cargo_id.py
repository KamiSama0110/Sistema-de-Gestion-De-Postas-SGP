"""cargo.ambito + cuadro.cargo_id con backfill desde el texto legacy

Revision ID: b4e2c9a17d05
Revises: 3f7d16d4fa4b
Create Date: 2026-11-29 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b4e2c9a17d05'
down_revision: Union[str, Sequence[str], None] = '3f7d16d4fa4b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

DESC_BACKFILL = 'Creado automáticamente desde cuadro.cargo'


def upgrade() -> None:
    """Agrega el ámbito al catálogo y vincula los cuadros con él."""
    op.add_column(
        'cargo',
        sa.Column('ambito', sa.String(length=20), nullable=False, server_default='ambos'),
    )
    op.create_check_constraint(
        'ck_cargo_ambito', 'cargo', "ambito IN ('asp', 'cuadro', 'ambos')"
    )

    # Paso 1: expandir. La columna queda nullable para poder backfillar.
    op.add_column('cuadro', sa.Column('cargo_id', sa.Integer(), nullable=True))

    # Paso 2: crear los cargos que solo existían como texto en cuadro.cargo.
    # Se agrupa por lower(trim(...)) para respetar ix_cargo_nombre_lower y
    # no duplicar nombres que difieran solo en mayúsculas o espacios.
    op.execute(
        f"""
        INSERT INTO cargo (nombre, descripcion, activo, ambito)
        SELECT n.nombre, '{DESC_BACKFILL}', true, 'cuadro'
        FROM (
            SELECT min(btrim(cargo)) AS nombre, lower(btrim(min(cargo))) AS clave
            FROM cuadro
            GROUP BY lower(btrim(cargo))
        ) n
        WHERE NOT EXISTS (
            SELECT 1 FROM cargo x WHERE lower(btrim(x.nombre)) = n.clave
        )
        """
    )

    # Paso 3: resolver cada cuadro al cargo ya existente o recién creado.
    op.execute(
        """
        UPDATE cuadro c
        SET cargo_id = x.id
        FROM cargo x
        WHERE lower(btrim(x.nombre)) = lower(btrim(c.cargo))
        """
    )

    # Paso 4: fallar explícitamente antes de poner NOT NULL.
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM cuadro WHERE cargo_id IS NULL) THEN
                RAISE EXCEPTION 'Backfill incompleto: hay cuadros sin cargo_id';
            END IF;
        END $$;
        """
    )

    op.alter_column('cuadro', 'cargo_id', nullable=False)
    op.create_index('ix_cuadro_cargo_id', 'cuadro', ['cargo_id'], unique=False)
    op.create_foreign_key('fk_cuadro_cargo_id', 'cuadro', 'cargo', ['cargo_id'], ['id'])


def downgrade() -> None:
    """Restaura el texto legacy y retira las columnas nuevas."""
    # Primero se copia el nombre canónico de vuelta a cuadro.cargo.
    op.execute(
        """
        UPDATE cuadro c
        SET cargo = x.nombre
        FROM cargo x
        WHERE c.cargo_id = x.id
        """
    )

    op.drop_constraint('fk_cuadro_cargo_id', 'cuadro', type_='foreignkey')
    op.drop_index('ix_cuadro_cargo_id', table_name='cuadro')
    op.drop_column('cuadro', 'cargo_id')

    # Solo se eliminan los cargos que esta migración creó y que nadie usa.
    op.execute(
        f"""
        DELETE FROM cargo
        WHERE descripcion = '{DESC_BACKFILL}'
          AND NOT EXISTS (SELECT 1 FROM asp a WHERE a.cargo_id = cargo.id)
        """
    )

    op.drop_constraint('ck_cargo_ambito', 'cargo', type_='check')
    op.drop_column('cargo', 'ambito')
