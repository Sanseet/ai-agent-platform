-- Schema for the AI Agent Platform.
-- Kept intentionally small: four tables are enough to demonstrate a real
-- Database Tool (parameterized reads), an async worker writing results,
-- and an audit trail of what the agent did -- without needing a large
-- seed dataset to reason about in an interview.

CREATE TABLE IF NOT EXISTS customers (
    id            INT AUTO_INCREMENT PRIMARY KEY,
    name          VARCHAR(120) NOT NULL,
    email         VARCHAR(160) NOT NULL UNIQUE,
    created_at    DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS orders (
    id            INT AUTO_INCREMENT PRIMARY KEY,
    customer_id   INT NOT NULL,
    product_name  VARCHAR(160) NOT NULL,
    amount        DECIMAL(10, 2) NOT NULL,
    status        ENUM('pending', 'shipped', 'delivered', 'cancelled') NOT NULL DEFAULT 'pending',
    created_at    DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (customer_id) REFERENCES customers(id)
);

-- Written by the async worker (RQ job) once a "sales report" request
-- finishes. The agent-service returns a job_id immediately and the client
-- polls for the row to appear / status to flip to 'done'.
CREATE TABLE IF NOT EXISTS reports (
    job_id        VARCHAR(64) PRIMARY KEY,
    report_type   VARCHAR(64) NOT NULL,
    status        ENUM('queued', 'running', 'done', 'failed') NOT NULL DEFAULT 'queued',
    result_json   JSON NULL,
    error_message VARCHAR(500) NULL,
    created_at    DATETIME DEFAULT CURRENT_TIMESTAMP,
    finished_at   DATETIME NULL
);

-- Audit log: every tool call the agent makes, so you can show an
-- interviewer "here's how I'd debug a bad agent decision in production".
CREATE TABLE IF NOT EXISTS agent_query_log (
    id            INT AUTO_INCREMENT PRIMARY KEY,
    user_query    VARCHAR(500) NOT NULL,
    tool_selected VARCHAR(64) NOT NULL,
    tool_args     JSON NULL,
    cache_hit     BOOLEAN DEFAULT FALSE,
    latency_ms    INT NULL,
    created_at    DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- 12 customers, ~35 orders spread across all four statuses -- enough
-- range that the sales-report summary and customer-order lookups look
-- like a real (if small) business, not a 3-row toy table.
INSERT INTO customers (name, email) VALUES
    ('Asha Rao', 'asha.rao@example.com'),
    ('Karan Mehta', 'karan.mehta@example.com'),
    ('Priya Nair', 'priya.nair@example.com'),
    ('Rohan Iyer', 'rohan.iyer@example.com'),
    ('Sneha Kulkarni', 'sneha.kulkarni@example.com'),
    ('Vikram Singh', 'vikram.singh@example.com'),
    ('Ananya Desai', 'ananya.desai@example.com'),
    ('Arjun Menon', 'arjun.menon@example.com'),
    ('Divya Patel', 'divya.patel@example.com'),
    ('Rahul Verma', 'rahul.verma@example.com'),
    ('Neha Joshi', 'neha.joshi@example.com'),
    ('Kabir Malhotra', 'kabir.malhotra@example.com')
ON DUPLICATE KEY UPDATE name = VALUES(name);

INSERT INTO orders (customer_id, product_name, amount, status, created_at) VALUES
    -- Asha Rao (1)
    (1, 'Wireless Mouse', 799.00, 'delivered', DATE_SUB(NOW(), INTERVAL 21 DAY)),
    (1, 'Mechanical Keyboard', 3499.00, 'shipped', DATE_SUB(NOW(), INTERVAL 2 DAY)),
    (1, 'Laptop Stand', 1499.00, 'pending', DATE_SUB(NOW(), INTERVAL 1 DAY)),

    -- Karan Mehta (2)
    (2, 'USB-C Hub', 1299.00, 'pending', DATE_SUB(NOW(), INTERVAL 1 DAY)),
    (2, 'Noise Cancelling Headphones', 8999.00, 'delivered', DATE_SUB(NOW(), INTERVAL 30 DAY)),

    -- Priya Nair (3)
    (3, '27-inch Monitor', 15999.00, 'delivered', DATE_SUB(NOW(), INTERVAL 18 DAY)),
    (3, 'Webcam', 2199.00, 'cancelled', DATE_SUB(NOW(), INTERVAL 10 DAY)),
    (3, 'Desk Lamp', 899.00, 'shipped', DATE_SUB(NOW(), INTERVAL 3 DAY)),

    -- Rohan Iyer (4)
    (4, 'Gaming Chair', 12499.00, 'delivered', DATE_SUB(NOW(), INTERVAL 45 DAY)),
    (4, 'Mechanical Keyboard', 3499.00, 'delivered', DATE_SUB(NOW(), INTERVAL 40 DAY)),
    (4, 'Mousepad XL', 599.00, 'pending', DATE_SUB(NOW(), INTERVAL 1 DAY)),

    -- Sneha Kulkarni (5)
    (5, '4K Webcam', 4499.00, 'shipped', DATE_SUB(NOW(), INTERVAL 4 DAY)),
    (5, 'External SSD 1TB', 6999.00, 'delivered', DATE_SUB(NOW(), INTERVAL 25 DAY)),
    (5, 'Ring Light', 1299.00, 'cancelled', DATE_SUB(NOW(), INTERVAL 12 DAY)),

    -- Vikram Singh (6)
    (6, 'Wireless Mouse', 799.00, 'delivered', DATE_SUB(NOW(), INTERVAL 60 DAY)),
    (6, 'USB-C Hub', 1299.00, 'delivered', DATE_SUB(NOW(), INTERVAL 55 DAY)),
    (6, 'Laptop Backpack', 2499.00, 'shipped', DATE_SUB(NOW(), INTERVAL 5 DAY)),
    (6, 'Portable Monitor', 10999.00, 'pending', DATE_SUB(NOW(), INTERVAL 1 DAY)),

    -- Ananya Desai (7)
    (7, 'Mechanical Keyboard', 3499.00, 'cancelled', DATE_SUB(NOW(), INTERVAL 8 DAY)),
    (7, 'Standing Desk Converter', 7999.00, 'delivered', DATE_SUB(NOW(), INTERVAL 35 DAY)),

    -- Arjun Menon (8)
    (8, 'Bluetooth Speaker', 2999.00, 'delivered', DATE_SUB(NOW(), INTERVAL 20 DAY)),
    (8, '27-inch Monitor', 15999.00, 'shipped', DATE_SUB(NOW(), INTERVAL 6 DAY)),
    (8, 'HDMI Cable Pack', 499.00, 'delivered', DATE_SUB(NOW(), INTERVAL 20 DAY)),

    -- Divya Patel (9)
    (9, 'Webcam', 2199.00, 'pending', DATE_SUB(NOW(), INTERVAL 1 DAY)),
    (9, 'Noise Cancelling Headphones', 8999.00, 'delivered', DATE_SUB(NOW(), INTERVAL 50 DAY)),
    (9, 'Desk Lamp', 899.00, 'cancelled', DATE_SUB(NOW(), INTERVAL 15 DAY)),

    -- Rahul Verma (10)
    (10, 'Gaming Chair', 12499.00, 'shipped', DATE_SUB(NOW(), INTERVAL 7 DAY)),
    (10, 'Mousepad XL', 599.00, 'delivered', DATE_SUB(NOW(), INTERVAL 28 DAY)),
    (10, 'External SSD 1TB', 6999.00, 'pending', DATE_SUB(NOW(), INTERVAL 1 DAY)),

    -- Neha Joshi (11)
    (11, 'Laptop Stand', 1499.00, 'delivered', DATE_SUB(NOW(), INTERVAL 33 DAY)),
    (11, '4K Webcam', 4499.00, 'delivered', DATE_SUB(NOW(), INTERVAL 22 DAY)),
    (11, 'Ring Light', 1299.00, 'shipped', DATE_SUB(NOW(), INTERVAL 4 DAY)),
    (11, 'Portable Monitor', 10999.00, 'cancelled', DATE_SUB(NOW(), INTERVAL 9 DAY)),

    -- Kabir Malhotra (12)
    (12, 'Standing Desk Converter', 7999.00, 'delivered', DATE_SUB(NOW(), INTERVAL 42 DAY)),
    (12, 'Bluetooth Speaker', 2999.00, 'shipped', DATE_SUB(NOW(), INTERVAL 2 DAY)),
    (12, 'Laptop Backpack', 2499.00, 'pending', DATE_SUB(NOW(), INTERVAL 1 DAY));
