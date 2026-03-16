CREATE DATABASE IF NOT EXISTS ecommerce;
USE ecommerce;

CREATE TABLE IF NOT EXISTS products (
    id    INT AUTO_INCREMENT PRIMARY KEY,
    name  VARCHAR(255) NOT NULL,
    price FLOAT        NOT NULL,
    stock INT          NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS orders (
    id         INT AUTO_INCREMENT PRIMARY KEY,
    product_id INT         NOT NULL,
    quantity   INT         NOT NULL,
    total      FLOAT       NOT NULL,
    status     VARCHAR(50) NOT NULL DEFAULT 'pending',
    created_at TIMESTAMP   DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS inventory (
    id           INT AUTO_INCREMENT PRIMARY KEY,
    product_id   INT          NOT NULL UNIQUE,
    product_name VARCHAR(255) NOT NULL,
    stock        INT          NOT NULL DEFAULT 0,
    reserved     INT          NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS analytics_events (
    id         INT AUTO_INCREMENT PRIMARY KEY,
    event_type VARCHAR(100) NOT NULL,
    payload    TEXT         NOT NULL,
    timestamp  BIGINT       NOT NULL,
    created_at TIMESTAMP    DEFAULT CURRENT_TIMESTAMP
);

-- ── Seed data ─────────────────────────────────────────────────────────────────
INSERT INTO products (name, price, stock) VALUES
    ('Laptop Pro 16',       1299.99,  50),
    ('Wireless Mouse',        29.99, 200),
    ('Mechanical Keyboard',   89.99, 150),
    ('USB-C Hub',             49.99, 100),
    ('4K Monitor',           399.99,  30);

INSERT INTO inventory (product_id, product_name, stock, reserved) VALUES
    (1, 'Laptop Pro 16',       50, 0),
    (2, 'Wireless Mouse',     200, 0),
    (3, 'Mechanical Keyboard', 150, 0),
    (4, 'USB-C Hub',          100, 0),
    (5, '4K Monitor',          30, 0);
