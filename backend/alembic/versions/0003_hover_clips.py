"""hover clips (vibrometry)

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-06 09:00:00.000000

Short hover videos attached to a flight, each processed into the vibrometric tensor V
(Beyond Flat Orthomosaic, Module 3).
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

import app.db.base

revision: str = '0003'
down_revision: str | None = '0002'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    T = app.db.base.UTCDateTime(timezone=True)
    op.create_table('hover_clips',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('survey_id', sa.String(length=32), nullable=False),
    sa.Column('filename', sa.String(length=255), nullable=False),
    sa.Column('storage_key', sa.String(length=255), nullable=False),
    sa.Column('size_bytes', sa.BigInteger(), nullable=False),
    sa.Column('content_type', sa.String(length=80), nullable=True),
    sa.Column('captured_at', T, nullable=True),
    sa.Column('lat', sa.Float(), nullable=False),
    sa.Column('lon', sa.Float(), nullable=False),
    sa.Column('altitude_m', sa.Float(), nullable=False),
    sa.Column('heading_deg', sa.Float(), nullable=False),
    sa.Column('hfov_deg', sa.Float(), nullable=False),
    sa.Column('wind', sa.String(length=16), nullable=True),
    sa.Column('note', sa.Text(), nullable=True),
    sa.Column('status', sa.String(length=16), nullable=False),
    sa.Column('attempts', sa.Integer(), nullable=False),
    sa.Column('locked_at', T, nullable=True),
    sa.Column('error', sa.Text(), nullable=True),
    sa.Column('v_key', sa.String(length=255), nullable=True),
    sa.Column('result', sa.JSON(), nullable=True),
    sa.Column('processed_at', T, nullable=True),
    sa.Column('created_by', sa.String(length=32), nullable=True),
    sa.Column('created_at', T, nullable=False),
    sa.Column('updated_at', T, nullable=False),
    sa.ForeignKeyConstraint(['survey_id'], ['surveys.id'], name=op.f('fk_hover_clips_survey_id_surveys'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_hover_clips_created_by_users'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_hover_clips'))
    )
    with op.batch_alter_table('hover_clips', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_hover_clips_status'), ['status'], unique=False)
        batch_op.create_index(batch_op.f('ix_hover_clips_survey_id'), ['survey_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_hover_clips_updated_at'), ['updated_at'], unique=False)


def downgrade() -> None:
    op.drop_table('hover_clips')
