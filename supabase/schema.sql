-- Generated from backend/app/models.py - do not edit by hand.
-- Apply in Supabase: SQL Editor -> paste -> Run (or psql "$DATABASE_URL" -f supabase/schema.sql)

CREATE TABLE catalog_products (
	id SERIAL NOT NULL, 
	name VARCHAR(200) NOT NULL, 
	brand VARCHAR(80), 
	quantity_label VARCHAR(40), 
	quantity_value FLOAT, 
	quantity_unit VARCHAR(8), 
	category VARCHAR(80), 
	image_url VARCHAR(500), 
	match_key VARCHAR(255) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (match_key)
);

CREATE INDEX ix_catalog_products_brand ON catalog_products (brand);
CREATE INDEX ix_catalog_products_name ON catalog_products (name);

CREATE TABLE categories (
	id SERIAL NOT NULL, 
	name VARCHAR(80) NOT NULL, 
	slug VARCHAR(100) NOT NULL, 
	parent_id INTEGER, 
	PRIMARY KEY (id), 
	UNIQUE (name), 
	FOREIGN KEY(parent_id) REFERENCES categories (id) ON DELETE SET NULL
);

CREATE UNIQUE INDEX ix_categories_slug ON categories (slug);

CREATE TABLE platforms (
	id SERIAL NOT NULL, 
	name VARCHAR(60) NOT NULL, 
	slug VARCHAR(60) NOT NULL, 
	base_url VARCHAR(200) NOT NULL, 
	color VARCHAR(9) NOT NULL, 
	is_active BOOLEAN NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (name)
);

CREATE UNIQUE INDEX ix_platforms_slug ON platforms (slug);

CREATE TABLE users (
	id SERIAL NOT NULL, 
	email VARCHAR(255) NOT NULL, 
	password_hash VARCHAR(255) NOT NULL, 
	full_name VARCHAR(120) NOT NULL, 
	role VARCHAR(8) NOT NULL, 
	is_active BOOLEAN NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id)
);

CREATE UNIQUE INDEX ix_users_email ON users (email);
CREATE INDEX ix_users_role ON users (role);

CREATE TABLE orders (
	id SERIAL NOT NULL, 
	customer_id INTEGER NOT NULL, 
	status VARCHAR(10) NOT NULL, 
	subtotal NUMERIC(12, 2) NOT NULL, 
	delivery_fee NUMERIC(12, 2) NOT NULL, 
	total NUMERIC(12, 2) NOT NULL, 
	shipping_name VARCHAR(120) NOT NULL, 
	shipping_phone VARCHAR(20) NOT NULL, 
	shipping_address TEXT NOT NULL, 
	payment_method VARCHAR(20) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(customer_id) REFERENCES users (id)
);

CREATE INDEX ix_orders_created_at ON orders (created_at);
CREATE INDEX ix_orders_customer_id ON orders (customer_id);
CREATE INDEX ix_orders_status ON orders (status);

CREATE TABLE price_snapshots (
	id SERIAL NOT NULL, 
	catalog_product_id INTEGER NOT NULL, 
	platform_id INTEGER NOT NULL, 
	pincode VARCHAR(10) NOT NULL, 
	price NUMERIC(12, 2) NOT NULL, 
	in_stock BOOLEAN NOT NULL, 
	scraped_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(catalog_product_id) REFERENCES catalog_products (id) ON DELETE CASCADE, 
	FOREIGN KEY(platform_id) REFERENCES platforms (id) ON DELETE CASCADE
);

CREATE INDEX ix_snapshot_product_time ON price_snapshots (catalog_product_id, scraped_at);

CREATE TABLE product_prices (
	id SERIAL NOT NULL, 
	catalog_product_id INTEGER NOT NULL, 
	platform_id INTEGER NOT NULL, 
	pincode VARCHAR(10) NOT NULL, 
	external_id VARCHAR(100), 
	external_title VARCHAR(300) NOT NULL, 
	url VARCHAR(500), 
	price NUMERIC(12, 2) NOT NULL, 
	mrp NUMERIC(12, 2), 
	discount_pct FLOAT, 
	in_stock BOOLEAN NOT NULL, 
	delivery_eta_minutes INTEGER, 
	match_score FLOAT, 
	scraped_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_price_product_platform_pin UNIQUE (catalog_product_id, platform_id, pincode), 
	FOREIGN KEY(catalog_product_id) REFERENCES catalog_products (id) ON DELETE CASCADE, 
	FOREIGN KEY(platform_id) REFERENCES platforms (id) ON DELETE CASCADE
);

CREATE INDEX ix_product_prices_catalog_product_id ON product_prices (catalog_product_id);
CREATE INDEX ix_product_prices_platform_id ON product_prices (platform_id);
CREATE INDEX ix_product_prices_scraped_at ON product_prices (scraped_at);

CREATE TABLE scrape_runs (
	id SERIAL NOT NULL, 
	platform_id INTEGER NOT NULL, 
	mode VARCHAR(10) NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	query_count INTEGER NOT NULL, 
	items_found INTEGER NOT NULL, 
	items_matched INTEGER NOT NULL, 
	error TEXT, 
	started_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	finished_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id), 
	FOREIGN KEY(platform_id) REFERENCES platforms (id) ON DELETE CASCADE
);

CREATE INDEX ix_scrape_runs_platform_id ON scrape_runs (platform_id);

CREATE TABLE vendors (
	id SERIAL NOT NULL, 
	user_id INTEGER NOT NULL, 
	store_name VARCHAR(120) NOT NULL, 
	slug VARCHAR(140) NOT NULL, 
	description TEXT, 
	phone VARCHAR(20), 
	gstin VARCHAR(15), 
	status VARCHAR(9) NOT NULL, 
	rejection_reason VARCHAR(255), 
	commission_rate NUMERIC(5, 4) NOT NULL, 
	approved_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_vendor_rate CHECK (commission_rate >= 0 AND commission_rate <= 1), 
	UNIQUE (user_id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE UNIQUE INDEX ix_vendors_slug ON vendors (slug);
CREATE INDEX ix_vendors_status ON vendors (status);

CREATE TABLE payments (
	id SERIAL NOT NULL, 
	order_id INTEGER NOT NULL, 
	amount NUMERIC(12, 2) NOT NULL, 
	method VARCHAR(20) NOT NULL, 
	provider VARCHAR(40) NOT NULL, 
	provider_ref VARCHAR(100), 
	status VARCHAR(18) NOT NULL, 
	refunded_amount NUMERIC(12, 2) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(order_id) REFERENCES orders (id) ON DELETE CASCADE
);

CREATE INDEX ix_payments_order_id ON payments (order_id);

CREATE TABLE products (
	id SERIAL NOT NULL, 
	vendor_id INTEGER NOT NULL, 
	category_id INTEGER, 
	name VARCHAR(200) NOT NULL, 
	description TEXT, 
	image_url VARCHAR(500), 
	unit VARCHAR(40), 
	price NUMERIC(12, 2) NOT NULL, 
	mrp NUMERIC(12, 2), 
	is_active BOOLEAN NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_product_price_positive CHECK (price > 0), 
	FOREIGN KEY(vendor_id) REFERENCES vendors (id) ON DELETE CASCADE, 
	FOREIGN KEY(category_id) REFERENCES categories (id) ON DELETE SET NULL
);

CREATE INDEX ix_products_category_id ON products (category_id);
CREATE INDEX ix_products_name ON products (name);
CREATE INDEX ix_products_vendor_active ON products (vendor_id, is_active);
CREATE INDEX ix_products_vendor_id ON products (vendor_id);

CREATE TABLE settlements (
	id SERIAL NOT NULL, 
	vendor_id INTEGER NOT NULL, 
	period_start DATE NOT NULL, 
	period_end DATE NOT NULL, 
	orders_count INTEGER NOT NULL, 
	gross_amount NUMERIC(12, 2) NOT NULL, 
	commission_amount NUMERIC(12, 2) NOT NULL, 
	net_payout NUMERIC(12, 2) NOT NULL, 
	status VARCHAR(7) NOT NULL, 
	reference VARCHAR(100), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	paid_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (id), 
	FOREIGN KEY(vendor_id) REFERENCES vendors (id)
);

CREATE INDEX ix_settlements_vendor_id ON settlements (vendor_id);

CREATE TABLE vendor_orders (
	id SERIAL NOT NULL, 
	order_id INTEGER NOT NULL, 
	vendor_id INTEGER NOT NULL, 
	status VARCHAR(10) NOT NULL, 
	subtotal NUMERIC(12, 2) NOT NULL, 
	commission_rate NUMERIC(5, 4) NOT NULL, 
	commission_amount NUMERIC(12, 2) NOT NULL, 
	vendor_payout NUMERIC(12, 2) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(order_id) REFERENCES orders (id) ON DELETE CASCADE, 
	FOREIGN KEY(vendor_id) REFERENCES vendors (id)
);

CREATE INDEX ix_vendor_orders_order_id ON vendor_orders (order_id);
CREATE INDEX ix_vendor_orders_status ON vendor_orders (status);
CREATE INDEX ix_vendor_orders_vendor_id ON vendor_orders (vendor_id);

CREATE TABLE commissions (
	id SERIAL NOT NULL, 
	vendor_order_id INTEGER NOT NULL, 
	vendor_id INTEGER NOT NULL, 
	rate NUMERIC(5, 4) NOT NULL, 
	gross_amount NUMERIC(12, 2) NOT NULL, 
	amount NUMERIC(12, 2) NOT NULL, 
	status VARCHAR(8) NOT NULL, 
	settlement_id INTEGER, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (vendor_order_id), 
	FOREIGN KEY(vendor_order_id) REFERENCES vendor_orders (id) ON DELETE CASCADE, 
	FOREIGN KEY(vendor_id) REFERENCES vendors (id), 
	FOREIGN KEY(settlement_id) REFERENCES settlements (id) ON DELETE SET NULL
);

CREATE INDEX ix_commissions_status ON commissions (status);
CREATE INDEX ix_commissions_vendor_id ON commissions (vendor_id);

CREATE TABLE inventory (
	product_id INTEGER NOT NULL, 
	quantity INTEGER NOT NULL, 
	low_stock_threshold INTEGER NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (product_id), 
	CONSTRAINT ck_inventory_non_negative CHECK (quantity >= 0), 
	FOREIGN KEY(product_id) REFERENCES products (id) ON DELETE CASCADE
);


CREATE TABLE order_items (
	id SERIAL NOT NULL, 
	order_id INTEGER NOT NULL, 
	vendor_order_id INTEGER NOT NULL, 
	product_id INTEGER, 
	product_name VARCHAR(200) NOT NULL, 
	unit_price NUMERIC(12, 2) NOT NULL, 
	quantity INTEGER NOT NULL, 
	line_total NUMERIC(12, 2) NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_order_item_qty CHECK (quantity > 0), 
	FOREIGN KEY(order_id) REFERENCES orders (id) ON DELETE CASCADE, 
	FOREIGN KEY(vendor_order_id) REFERENCES vendor_orders (id) ON DELETE CASCADE, 
	FOREIGN KEY(product_id) REFERENCES products (id) ON DELETE SET NULL
);

CREATE INDEX ix_order_items_order_id ON order_items (order_id);
CREATE INDEX ix_order_items_vendor_order_id ON order_items (vendor_order_id);

-- ---------------------------------------------------------------------------
-- Supabase hardening: the FastAPI backend connects as the `postgres` role and
-- enforces authorization itself (JWT + role checks). Enable RLS with no
-- policies so the auto-generated Supabase REST/anon API cannot read or write
-- these tables directly from the browser.
-- ---------------------------------------------------------------------------
DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY['users','vendors','categories','products','inventory','orders','vendor_orders',
    'order_items','payments','commissions','settlements','platforms','catalog_products','product_prices',
    'price_snapshots','scrape_runs']
  LOOP
    EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
  END LOOP;
END $$;
