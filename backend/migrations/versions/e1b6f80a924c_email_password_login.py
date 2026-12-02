"""Email-verified password login and session invalidation on password reset."""
from alembic import op
import sqlalchemy as sa

revision = 'e1b6f80a924c'
down_revision = 'd9a5021c4e73'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('users', sa.Column('password_hash', sa.String(255), nullable=True))
    op.add_column('users', sa.Column('session_version', sa.Integer(), nullable=False, server_default='0'))


def downgrade():
    op.drop_column('users', 'session_version')
    op.drop_column('users', 'password_hash')
