"""añadir sesion_version a usuario

Revision ID: d7a4c1e9b2f3
Revises: b51ee25c5018
Create Date: 2026-12-20 03:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd7a4c1e9b2f3'
down_revision: Union[str, Sequence[str], None] = 'b51ee25c5018'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Los tokens emitidos antes de un cambio de credenciales dejan de ser válidos."""
    op.add_column(
        'usuario',
        sa.Column(
            'sesion_version',
            sa.Integer(),
            server_default='0',
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column('usuario', 'sesion_version')
