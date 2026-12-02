"""Variant inventory, addresses, order requests and verified purchase reviews."""
from alembic import op
import sqlalchemy as sa
revision = 'd9a5021c4e73'
down_revision = 'b7c4a3d2160f'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('products', sa.Column('custom_gallery', sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column('products', sa.Column('gallery', sa.JSON(), nullable=False, server_default='[]'))
    op.add_column('products', sa.Column('size_guide', sa.JSON(), nullable=False, server_default='{}'))
    op.create_table('product_variants',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('product_id', sa.Integer(), sa.ForeignKey('products.id'), nullable=False),
        sa.Column('source_variant_key', sa.String(100), unique=True),
        sa.Column('sku', sa.String(120), nullable=False, server_default=''),
        sa.Column('size', sa.String(80), nullable=False),
        sa.Column('color', sa.String(80), nullable=False),
        sa.Column('stock', sa.Integer(), nullable=False),
        sa.Column('price_paise', sa.Integer(), nullable=False),
        sa.Column('mrp_paise', sa.Integer()),
        sa.Column('image', sa.String(500), nullable=False, server_default=''),
        sa.Column('source_url', sa.String(700), nullable=False, server_default=''),
        sa.Column('active', sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.UniqueConstraint('product_id', 'size', 'color'),
        sa.CheckConstraint('stock >= 0'), sa.CheckConstraint('price_paise > 0'))
    op.create_index('ix_product_variants_product_id', 'product_variants', ['product_id'])
    op.execute("INSERT INTO product_variants (product_id, size, color, stock, price_paise, mrp_paise, image, active) SELECT id, 'One Size', 'As pictured', stock, price_paise, mrp_paise, image, active FROM products")
    op.add_column('cart_items', sa.Column('variant_id', sa.Integer(), nullable=True))
    op.execute('UPDATE cart_items SET variant_id = (SELECT id FROM product_variants WHERE product_variants.product_id = cart_items.product_id)')
    op.alter_column('cart_items', 'variant_id', nullable=False)
    op.create_foreign_key('fk_cart_variant', 'cart_items', 'product_variants', ['variant_id'], ['id'])
    op.create_index('ix_cart_items_variant_id', 'cart_items', ['variant_id'])
    inspector = sa.inspect(op.get_bind())
    old = next(c['name'] for c in inspector.get_unique_constraints('cart_items') if set(c['column_names']) == {'user_id', 'product_id'})
    op.drop_constraint(old, 'cart_items', type_='unique')
    op.create_unique_constraint('uq_cart_user_variant', 'cart_items', ['user_id', 'variant_id'])
    op.add_column('order_items', sa.Column('variant_id', sa.Integer(), nullable=True))
    op.add_column('order_items', sa.Column('cart_item_id', sa.Integer(), nullable=True))
    op.add_column('order_items', sa.Column('size', sa.String(80), nullable=False, server_default=''))
    op.add_column('order_items', sa.Column('color', sa.String(80), nullable=False, server_default=''))
    op.execute('UPDATE order_items SET variant_id = (SELECT id FROM product_variants WHERE product_variants.product_id = order_items.product_id)')
    op.execute("UPDATE order_items SET size = 'One Size', color = 'As pictured'")
    op.create_foreign_key('fk_order_item_variant', 'order_items', 'product_variants', ['variant_id'], ['id'])
    for name, typ, default in [('subtotal_paise', sa.Integer(), '0'), ('shipping_paise', sa.Integer(), '0'), ('shipping_address', sa.JSON(), '{}'), ('delivery_window', sa.JSON(), '{}')]:
        op.add_column('orders', sa.Column(name, typ, nullable=False, server_default=default))
    op.execute('UPDATE orders SET subtotal_paise = amount_paise')
    op.add_column('orders', sa.Column('delivered_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('orders', sa.Column('stock_released', sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_table('addresses',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('name', sa.String(100), nullable=False), sa.Column('phone', sa.String(10), nullable=False),
        sa.Column('line1', sa.String(200), nullable=False), sa.Column('line2', sa.String(200), nullable=False, server_default=''),
        sa.Column('city', sa.String(100), nullable=False), sa.Column('state', sa.String(100), nullable=False),
        sa.Column('pincode', sa.String(6), nullable=False), sa.Column('label', sa.String(30), nullable=False, server_default='Home'),
        sa.Column('is_default', sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_index('ix_addresses_user_id', 'addresses', ['user_id'])
    op.create_table('order_requests',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('order_id', sa.String(36), sa.ForeignKey('orders.id'), nullable=False),
        sa.Column('kind', sa.String(12), nullable=False), sa.Column('reason', sa.String(1000), nullable=False),
        sa.Column('status', sa.String(20), nullable=False, server_default='requested'),
        sa.Column('admin_note', sa.String(1000), nullable=False, server_default=''),
        sa.Column('amount_paise', sa.Integer(), nullable=False),
        sa.Column('refund_status', sa.String(20), nullable=False, server_default='not_required'),
        sa.Column('refund_id', sa.String(100), unique=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint('order_id', 'kind'))
    op.create_index('ix_order_requests_order_id', 'order_requests', ['order_id'])
    op.create_table('reviews',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('product_id', sa.Integer(), sa.ForeignKey('products.id'), nullable=False),
        sa.Column('order_item_id', sa.Integer(), sa.ForeignKey('order_items.id'), nullable=False),
        sa.Column('rating', sa.Integer(), nullable=False), sa.Column('title', sa.String(100), nullable=False, server_default=''),
        sa.Column('body', sa.String(2000), nullable=False), sa.Column('photos', sa.JSON(), nullable=False, server_default='[]'),
        sa.Column('is_demo', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('visible', sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint('user_id', 'product_id'), sa.CheckConstraint('rating >= 1 AND rating <= 5'))
    op.create_index('ix_reviews_user_id', 'reviews', ['user_id'])
    op.create_index('ix_reviews_product_id', 'reviews', ['product_id'])


def downgrade():
    op.drop_table('reviews')
    op.drop_table('order_requests')
    op.drop_table('addresses')
    for column in ['subtotal_paise', 'shipping_paise', 'shipping_address', 'delivery_window', 'delivered_at', 'stock_released']:
        op.drop_column('orders', column)
    op.drop_constraint('fk_order_item_variant', 'order_items', type_='foreignkey')
    for column in ['variant_id', 'cart_item_id', 'size', 'color']:
        op.drop_column('order_items', column)
    op.drop_constraint('uq_cart_user_variant', 'cart_items', type_='unique')
    # Downgrade intentionally fails if separate variants of one product remain in a cart.
    op.create_unique_constraint('cart_items_user_id_product_id_key', 'cart_items', ['user_id', 'product_id'])
    op.drop_constraint('fk_cart_variant', 'cart_items', type_='foreignkey')
    op.drop_index('ix_cart_items_variant_id', table_name='cart_items')
    op.drop_column('cart_items', 'variant_id')
    op.drop_table('product_variants')
    op.drop_column('products', 'custom_gallery')
    op.drop_column('products', 'gallery')
    op.drop_column('products', 'size_guide')
