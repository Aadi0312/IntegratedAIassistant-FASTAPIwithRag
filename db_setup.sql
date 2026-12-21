CREATE TABLE IF NOT EXISTS orders (
    order_id INT PRIMARY KEY,
    customer_id INT NOT NULL,
    status VARCHAR(40) NOT NULL,
    shipped_date DATE,
    total_amount NUMERIC(10, 2) NOT NULL
);

CREATE TABLE IF NOT EXISTS order_items (
    item_id SERIAL PRIMARY KEY,
    order_id INT NOT NULL REFERENCES orders(order_id) ON DELETE CASCADE,
    product_name VARCHAR(100) NOT NULL,
    quantity INT NOT NULL,
    unit_price NUMERIC(10, 2) NOT NULL
);

INSERT INTO orders (order_id, customer_id, status, shipped_date, total_amount) VALUES
(1041, 1, 'Delivered',        '2026-03-10', 2499.00),
(1042, 3, 'Out for delivery', '2026-03-12', 1899.00),
(1043, 2, 'Processing',       NULL,         5499.00),
(1044, 1, 'Shipped',          '2026-03-14',  799.00),
(1045, 4, 'Cancelled',        NULL,         1299.00),
(1046, 5, 'Delivered',        '2026-03-08', 3200.00),
(1047, 3, 'Delivered',        '2026-03-05',  999.00),
(1048, 2, 'Shipped',          '2026-03-15', 4100.00),
(1049, 4, 'Processing',       NULL,          650.00),
(1050, 5, 'Out for delivery', '2026-03-16', 2150.00),
(1051, 1, 'Delivered',        '2026-03-01', 1500.00),
(1052, 2, 'Delivered',        '2026-03-02', 8999.00),
(1053, 3, 'Processing',       NULL,         1750.00),
(1054, 4, 'Shipped',          '2026-03-17', 2300.00),
(1055, 5, 'Delivered',        '2026-03-03',  499.00),
(1056, 1, 'Out for delivery', '2026-03-18', 3450.00),
(1057, 2, 'Cancelled',        NULL,         1100.00),
(1058, 3, 'Delivered',        '2026-03-06', 2750.00),
(1059, 4, 'Delivered',        '2026-03-09', 1800.00),
(1060, 5, 'Shipped',          '2026-03-19', 4900.00)
ON CONFLICT (order_id) DO NOTHING;

INSERT INTO order_items (order_id, product_name, quantity, unit_price) VALUES
(1041, 'Wireless Mouse', 2, 1249.50),
(1042, 'Mechanical Keyboard', 1, 1899.00),
(1043, '27-inch Monitor', 1, 5499.00),
(1044, 'USB-C Hub', 1, 799.00),
(1045, 'Laptop Stand', 1, 1299.00),
(1046, 'Bluetooth Headset', 1, 3200.00),
(1047, 'HDMI Cable', 2, 499.50),
(1048, 'External SSD 1TB', 1, 4100.00),
(1049, 'Desk Mat', 1, 650.00),
(1050, 'Webcam HD', 1, 2150.00),
(1051, 'Wireless Charger', 1, 1500.00),
(1052, 'Office Chair', 1, 8999.00),
(1053, 'Notebook Cooler', 1, 1750.00),
(1054, 'Ring Light', 1, 2300.00),
(1055, 'Mouse Pad XL', 1, 499.00),
(1056, 'Bluetooth Speaker', 1, 3450.00),
(1057, 'Phone Tripod', 1, 1100.00),
(1058, 'Portable Power Bank', 1, 2750.00),
(1059, 'Smart Plug 2-Pack', 1, 1800.00),
(1060, 'Wi-Fi 6 Router', 1, 4900.00);

-- Read-only database user for the assistant
CREATE USER assistant_ro WITH PASSWORD 'ReadOnlyPass123!';
GRANT CONNECT ON DATABASE assistant_orders TO assistant_ro;
GRANT USAGE ON SCHEMA public TO assistant_ro;
GRANT SELECT ON orders, order_items TO assistant_ro;