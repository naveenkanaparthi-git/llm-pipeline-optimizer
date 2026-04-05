-- Sample schema for the slow queries above

CREATE TABLE IF NOT EXISTS customers (
    id          BIGINT PRIMARY KEY,
    email       VARCHAR(255) NOT NULL,
    name        VARCHAR(255),
    region      VARCHAR(50),
    created_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at  TIMESTAMP
);

CREATE INDEX idx_customers_email ON customers (email);
CREATE INDEX idx_customers_created_at ON customers (created_at);

CREATE TABLE IF NOT EXISTS categories (
    id    INT PRIMARY KEY,
    name  VARCHAR(100) NOT NULL,
    slug  VARCHAR(100)
);

CREATE TABLE IF NOT EXISTS products (
    id          BIGINT PRIMARY KEY,
    category_id INT REFERENCES categories(id),
    name        VARCHAR(255) NOT NULL,
    sku         VARCHAR(100),
    price       NUMERIC(12, 2),
    created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_products_category_id ON products (category_id);

CREATE TABLE IF NOT EXISTS orders (
    id          BIGINT PRIMARY KEY,
    customer_id BIGINT REFERENCES customers(id),
    product_id  BIGINT REFERENCES products(id),
    amount      NUMERIC(12, 2),
    status      VARCHAR(50),
    created_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_orders_customer_id ON orders (customer_id);
CREATE INDEX idx_orders_status ON orders (status);
CREATE INDEX idx_orders_created_at ON orders (created_at);

CREATE TABLE IF NOT EXISTS cancelled_orders (
    order_id     BIGINT,
    status       VARCHAR(50),
    cancelled_at TIMESTAMP
);
