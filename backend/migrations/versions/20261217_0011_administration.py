"""Administration : formule de l'entreprise (offerte ou non), suspension et journal des actions.

Révision : 0011
Précédente : 0010
Créée le : 2026-12-17 23:30:04.815269
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = '0011'
down_revision: str | None = '0010'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('journal_admin',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('admin_email', sa.String(length=320), nullable=False),
    sa.Column('action', sa.String(length=40), nullable=False),
    sa.Column('entreprise_id', sa.Uuid(), nullable=True),
    sa.Column('detail', sa.String(length=500), nullable=True),
    sa.Column('ip', sa.String(length=45), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('journal_admin', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_journal_admin_created_at'), ['created_at'], unique=False)
        batch_op.create_index(batch_op.f('ix_journal_admin_entreprise_id'), ['entreprise_id'], unique=False)

    with op.batch_alter_table('entreprises', schema=None) as batch_op:
        batch_op.add_column(sa.Column('formule', sa.String(length=20), server_default='decouverte', nullable=False))
        batch_op.add_column(sa.Column('formule_offerte', sa.Boolean(), server_default=sa.false(), nullable=False))
        batch_op.add_column(sa.Column('suspendue_le', sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column('suspension_motif', sa.String(length=300), nullable=True))



def downgrade() -> None:
    with op.batch_alter_table('entreprises', schema=None) as batch_op:
        batch_op.drop_column('suspension_motif')
        batch_op.drop_column('suspendue_le')
        batch_op.drop_column('formule_offerte')
        batch_op.drop_column('formule')

    with op.batch_alter_table('journal_admin', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_journal_admin_entreprise_id'))
        batch_op.drop_index(batch_op.f('ix_journal_admin_created_at'))

    op.drop_table('journal_admin')
