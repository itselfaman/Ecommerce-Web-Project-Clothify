"""Branded clothing taxonomy, source prices and explicit demo inventory."""
from alembic import op
import sqlalchemy as sa
revision = 'b7c4a3d2160f'
down_revision = 'dac85635f827'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('orders', sa.Column('is_demo', sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column('products', sa.Column('brand', sa.String(100), nullable=False, server_default=''))
    op.add_column('products', sa.Column('audience', sa.String(10), nullable=False, server_default='Men'))
    op.add_column('products', sa.Column('mrp_paise', sa.Integer(), nullable=True))
    op.add_column('products', sa.Column('is_demo', sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column('products', sa.Column('source_key', sa.String(160), nullable=True))
    op.add_column('products', sa.Column('source_url', sa.String(700), nullable=False, server_default=''))
    op.add_column('products', sa.Column('image_source_url', sa.String(1000), nullable=False, server_default=''))
    op.add_column('products', sa.Column('price_variant', sa.String(180), nullable=False, server_default=''))
    op.add_column('products', sa.Column('price_checked_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('products', sa.Column('available_sizes', sa.JSON(), nullable=False, server_default='[]'))
    op.create_index('ix_products_brand', 'products', ['brand'])
    op.create_index('ix_products_audience', 'products', ['audience'])
    op.create_index('ix_products_source_key', 'products', ['source_key'], unique=True)


def downgrade():
    op.drop_column('orders', 'is_demo')
    op.drop_index('ix_products_source_key', table_name='products')
    op.drop_index('ix_products_audience', table_name='products')
    op.drop_index('ix_products_brand', table_name='products')
    for column in ['available_sizes', 'price_checked_at', 'price_variant', 'image_source_url', 'source_url', 'source_key', 'is_demo', 'mrp_paise', 'audience', 'brand']:
        op.drop_column('products', column)
