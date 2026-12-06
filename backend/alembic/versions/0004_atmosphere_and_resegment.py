"""per-flight atmosphere and segmentation-only jobs

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-06 12:00:00.000000

surveys.kd / surveys.wind_ms: the diffuse-light fraction and wind logged for a flight, read by
GonioVibroNet. processing_jobs.kind: "full" (photogrammetry onwards) or "resegment" (segmentation
and zoning again on the stored orthomosaic and G, e.g. once hover clips have been processed).
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0004'
down_revision: str | None = '0003'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table('surveys') as b:
        b.add_column(sa.Column('kd', sa.Float(), nullable=True))
        b.add_column(sa.Column('wind_ms', sa.Float(), nullable=True))
    with op.batch_alter_table('processing_jobs') as b:
        b.add_column(sa.Column('kind', sa.String(length=16), nullable=False, server_default='full'))


def downgrade() -> None:
    with op.batch_alter_table('processing_jobs') as b:
        b.drop_column('kind')
    with op.batch_alter_table('surveys') as b:
        b.drop_column('wind_ms')
        b.drop_column('kd')
