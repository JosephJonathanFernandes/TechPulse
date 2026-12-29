"""Add V5 source consecutive_failures and briefing_snapshots

Revision ID: b6d7e94a3650
Revises: fb007c9aedb1
Create Date: 2026-12-29 12:16:34.324572

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'b6d7e94a3650'
down_revision = 'fb007c9aedb1'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'briefing_snapshots',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('briefing_type', sa.String(length=32), nullable=False),
        sa.Column('title', sa.String(length=250), nullable=False),
        sa.Column('posture', sa.String(length=24), nullable=False),
        sa.Column('event_count', sa.Integer(), nullable=False),
        sa.Column('content_markdown', sa.Text(), nullable=False),
        sa.Column('metadata_json', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('briefing_snapshots', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_briefing_snapshots_briefing_type'), ['briefing_type'], unique=False)
        batch_op.create_index(batch_op.f('ix_briefing_snapshots_created_at'), ['created_at'], unique=False)

    with op.batch_alter_table('sources', schema=None) as batch_op:
        batch_op.add_column(sa.Column('consecutive_failures', sa.Integer(), server_default='0', nullable=False))


def downgrade():
    with op.batch_alter_table('sources', schema=None) as batch_op:
        batch_op.drop_column('consecutive_failures')

    with op.batch_alter_table('briefing_snapshots', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_briefing_snapshots_created_at'))
        batch_op.drop_index(batch_op.f('ix_briefing_snapshots_briefing_type'))

    op.drop_table('briefing_snapshots')
