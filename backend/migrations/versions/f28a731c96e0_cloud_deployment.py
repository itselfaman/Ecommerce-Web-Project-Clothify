"""Track catalog imports and protect backend-owned data from Supabase public roles."""
from alembic import op
import sqlalchemy as sa

revision = 'f28a731c96e0'
down_revision = 'e1b6f80a924c'
branch_labels = None
depends_on = None
TABLES = ('users', 'products', 'product_variants', 'cart_items', 'wishlist_items',
          'orders', 'order_items', 'addresses', 'order_requests', 'reviews', 'catalog_import_state')


def upgrade():
    op.create_table('catalog_import_state', sa.Column('key', sa.String(80), primary_key=True),
                    sa.Column('fingerprint', sa.String(64), nullable=False))
    connection = op.get_bind()
    if connection.dialect.name == 'postgresql':
        roles = connection.execute(sa.text("SELECT rolname FROM pg_roles WHERE rolname IN ('anon', 'authenticated')")).scalars().all()
        # Supabase's automatic Data API must not expose private backend tables.
        # The backend connects as their owner; application access stays in FastAPI.
        if roles:
            preparer = connection.dialect.identifier_preparer
            for table in TABLES:
                quoted = preparer.quote(table)
                op.execute(sa.text(f'ALTER TABLE {quoted} ENABLE ROW LEVEL SECURITY'))
                for role in roles:
                    op.execute(sa.text(f'REVOKE ALL PRIVILEGES ON TABLE {quoted} FROM {preparer.quote(role)}'))


def downgrade():
    # Preserve cloud privacy restrictions when rolling back the marker table.
    op.drop_table('catalog_import_state')
