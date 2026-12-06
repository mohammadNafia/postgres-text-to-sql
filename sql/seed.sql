-- Demo schema and data for the prototype.
-- Create the database first (`createdb ai_prototype`), then:
--   psql -d ai_prototype -f sql/seed.sql
-- docker-compose.yml mounts this file into the Postgres init directory.

CREATE TABLE customers (
    customer_id SERIAL PRIMARY KEY,
    full_name VARCHAR(100) NOT NULL,
    email VARCHAR(255) UNIQUE NOT NULL,
    registration_date DATE DEFAULT CURRENT_DATE,
    lifetime_value DECIMAL(10, 2) DEFAULT 0.00
);

CREATE TABLE orders (
    order_id SERIAL PRIMARY KEY,
    customer_id INT REFERENCES customers(customer_id),
    order_status VARCHAR(20) CHECK (order_status IN ('pending', 'shipped', 'delivered', 'cancelled')),
    total_amount DECIMAL(10, 2) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

INSERT INTO customers (full_name, email, registration_date, lifetime_value) VALUES
('Alice Smith', 'alice@test.com', '2025-01-10', 150.00),
('Bob Jones', 'bob@test.com', '2025-02-15', 0.00);

INSERT INTO orders (customer_id, order_status, total_amount) VALUES
(1, 'delivered', 100.00),
(1, 'pending', 50.00);
