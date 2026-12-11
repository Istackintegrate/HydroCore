-- Equipment and maintenance, distribution and sales returns.

CREATE TABLE equipment (
    id                        INTEGER PRIMARY KEY,
    name                      TEXT NOT NULL UNIQUE COLLATE NOCASE,
    kind                      TEXT NOT NULL CHECK (kind IN
                              ('production_machine','water_treatment','storage_tank','pump','generator','vehicle','other')),
    serial_number             TEXT,
    location                  TEXT,
    status                    TEXT NOT NULL DEFAULT 'operational'
                              CHECK (status IN ('operational','under_maintenance','broken_down','retired')),
    maintenance_interval_days INTEGER CHECK (maintenance_interval_days > 0),
    last_serviced_on          TEXT,
    created_at                TEXT NOT NULL,
    updated_at                TEXT NOT NULL
);

CREATE TABLE maintenance_records (
    id               INTEGER PRIMARY KEY,
    equipment_id     INTEGER NOT NULL REFERENCES equipment(id),
    kind             TEXT NOT NULL CHECK (kind IN ('scheduled','breakdown','repair','inspection')),
    description      TEXT NOT NULL,
    started_at       TEXT NOT NULL,
    completed_at     TEXT,
    downtime_minutes INTEGER NOT NULL DEFAULT 0 CHECK (downtime_minutes >= 0),
    cost_kobo        INTEGER NOT NULL DEFAULT 0 CHECK (cost_kobo >= 0),
    expense_id       INTEGER REFERENCES expenses(id),
    performed_by     TEXT,
    recorded_by      INTEGER REFERENCES users(id),
    created_at       TEXT NOT NULL
);
CREATE INDEX ix_maintenance_equipment ON maintenance_records(equipment_id, started_at);

CREATE TABLE vehicles (
    id            INTEGER PRIMARY KEY,
    plate_number  TEXT NOT NULL UNIQUE COLLATE NOCASE,
    description   TEXT,
    capacity_bags INTEGER CHECK (capacity_bags > 0),
    is_active     INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at    TEXT NOT NULL
);

CREATE TABLE drivers (
    id             INTEGER PRIMARY KEY,
    full_name      TEXT NOT NULL,
    phone          TEXT,
    licence_number TEXT,
    is_active      INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at     TEXT NOT NULL
);

CREATE TABLE deliveries (
    id               INTEGER PRIMARY KEY,
    delivery_number  TEXT NOT NULL UNIQUE,
    order_id         INTEGER NOT NULL UNIQUE REFERENCES sales_orders(id),
    vehicle_id       INTEGER REFERENCES vehicles(id),
    driver_id        INTEGER REFERENCES drivers(id),
    status           TEXT NOT NULL DEFAULT 'scheduled'
                     CHECK (status IN ('scheduled','dispatched','delivered','failed','cancelled')),
    destination      TEXT NOT NULL,
    scheduled_for    TEXT NOT NULL,
    dispatched_at    TEXT,
    delivered_at     TEXT,
    received_by_name TEXT,
    notes            TEXT,
    created_by       INTEGER REFERENCES users(id),
    created_at       TEXT NOT NULL,
    updated_at       TEXT NOT NULL
);
CREATE INDEX ix_deliveries_status ON deliveries(status, scheduled_for);

CREATE TABLE sales_returns (
    id           INTEGER PRIMARY KEY,
    order_id     INTEGER NOT NULL REFERENCES sales_orders(id),
    delivery_id  INTEGER REFERENCES deliveries(id),
    product_id   INTEGER NOT NULL REFERENCES products(id),
    bags         INTEGER NOT NULL CHECK (bags > 0),
    condition    TEXT NOT NULL CHECK (condition IN ('good','damaged')),
    credit_kobo  INTEGER NOT NULL CHECK (credit_kobo >= 0),
    reason       TEXT NOT NULL,
    created_by   INTEGER REFERENCES users(id),
    created_at   TEXT NOT NULL
);
CREATE INDEX ix_sales_returns_order ON sales_returns(order_id);
CREATE INDEX ix_sales_returns_time ON sales_returns(created_at);
