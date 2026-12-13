BEGIN;
CREATE TABLE roles (
    id INTEGER PRIMARY KEY,
    code VARCHAR(12) NOT NULL UNIQUE,
    name VARCHAR(40) NOT NULL UNIQUE CHECK (length(btrim(name)) > 0)
);

INSERT INTO roles (id, code, name) VALUES
    (1, 'employee', 'Сотрудник'),
    (2, 'admin', 'Администратор');

CREATE TABLE bag_statuses (
    id INTEGER PRIMARY KEY,
    code VARCHAR(12) NOT NULL UNIQUE,
    name VARCHAR(40) NOT NULL UNIQUE CHECK (length(btrim(name)) > 0)
);

INSERT INTO bag_statuses (id, code, name) VALUES
    (1, 'registered', 'Зарегистрирован'),
    (2, 'loaded', 'Погружен'),
    (3, 'unloaded', 'Выгружен'),
    (4, 'issued', 'Выдан');

CREATE TABLE flight_statuses (
    id INTEGER PRIMARY KEY,
    code VARCHAR(12) NOT NULL UNIQUE,
    name VARCHAR(40) NOT NULL UNIQUE CHECK (length(btrim(name)) > 0)
);

INSERT INTO flight_statuses (id, code, name) VALUES
    (1, 'planned', 'Запланирован'),
    (2, 'departed', 'Вылетел'),
    (3, 'arrived', 'Прибыл'),
    (4, 'cancelled', 'Отменён');

CREATE TABLE plane_models (
    id SERIAL PRIMARY KEY,
    name VARCHAR(80) NOT NULL UNIQUE CHECK (length(btrim(name)) > 0)
);

-- Создание структуры БД airport_baggage.
-- Выполнять один раз в пустой базе airport_baggage через pgAdmin 4 -> Query Tool.
-- Скрипт не удаляет существующие таблицы и данные.

CREATE TABLE passengers (
    id SERIAL PRIMARY KEY,
    last_name VARCHAR(70) NOT NULL,
    first_name VARCHAR(70) NOT NULL,
    middle_name VARCHAR(70) NOT NULL DEFAULT '',
    CONSTRAINT nonblank_first_name CHECK (length(btrim(first_name)) > 0),
    CONSTRAINT nonblank_last_name CHECK (length(btrim(last_name)) > 0)
);

CREATE INDEX ix_passengers_last_name ON passengers (last_name);

CREATE TABLE planes (
    id SERIAL PRIMARY KEY,
    model_id INTEGER NOT NULL REFERENCES plane_models(id),
    tail VARCHAR(30) NOT NULL UNIQUE,
    max_mass NUMERIC(12, 2) NOT NULL,
    max_volume NUMERIC(14, 3) NOT NULL,
    CONSTRAINT positive_max_mass CHECK (max_mass > 0 AND max_mass < 'Infinity'::numeric),
    CONSTRAINT positive_max_volume CHECK (max_volume > 0 AND max_volume < 'Infinity'::numeric),
    CONSTRAINT nonblank_tail CHECK (length(btrim(tail)) > 0)
);

CREATE TABLE users (
    id SERIAL PRIMARY KEY,
    login VARCHAR(40) NOT NULL UNIQUE,
    name VARCHAR(160) NOT NULL,
    password_hash VARCHAR(60) NOT NULL,
    role_id INTEGER NOT NULL REFERENCES roles(id),
    blocked BOOLEAN NOT NULL DEFAULT FALSE,
    CONSTRAINT bcrypt_hash CHECK (password_hash ~ '^[$]2[aby][$][0-9]{2}[$][./A-Za-z0-9]{53}$'),
    CONSTRAINT nonblank_name CHECK (length(btrim(name)) > 0),
    CONSTRAINT valid_login CHECK (length(login) >= 3 AND login = lower(btrim(login)))
);

CREATE TABLE audit_log (
    id SERIAL PRIMARY KEY,
    actor_id INTEGER,
    actor_login VARCHAR(40) NOT NULL,
    action VARCHAR(80) NOT NULL,
    details JSONB NOT NULL,
    happened_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
    CONSTRAINT fk_audit_log_actor_id_users FOREIGN KEY (actor_id)
        REFERENCES users (id) ON DELETE RESTRICT
);

CREATE TABLE flights (
    id SERIAL PRIMARY KEY,
    number VARCHAR(24) NOT NULL UNIQUE,
    origin VARCHAR(80) NOT NULL,
    destination VARCHAR(80) NOT NULL,
    departure TIMESTAMP WITH TIME ZONE NOT NULL,
    arrival TIMESTAMP WITH TIME ZONE NOT NULL,
    plane_id INTEGER NOT NULL,
    status_id INTEGER NOT NULL DEFAULT 1 REFERENCES flight_statuses(id),
    CONSTRAINT valid_schedule CHECK (arrival > departure),
    CONSTRAINT nonblank_destination CHECK (length(btrim(destination)) > 0),
    CONSTRAINT nonblank_number CHECK (length(btrim(number)) > 0),
    CONSTRAINT nonblank_origin CHECK (length(btrim(origin)) > 0),
    CONSTRAINT different_cities CHECK (lower(origin) <> lower(destination)),
    CONSTRAINT fk_flights_plane_id_planes FOREIGN KEY (plane_id)
        REFERENCES planes (id) ON DELETE RESTRICT
);

CREATE INDEX ix_flights_plane_id ON flights (plane_id);

CREATE TABLE bags (
    id SERIAL PRIMARY KEY,
    tag VARCHAR(40) NOT NULL UNIQUE,
    passenger_id INTEGER NOT NULL,
    flight_id INTEGER NOT NULL,
    mass NUMERIC(9, 2) NOT NULL,
    length NUMERIC(9, 2) NOT NULL,
    width NUMERIC(9, 2) NOT NULL,
    height NUMERIC(9, 2) NOT NULL,
    status_id INTEGER NOT NULL DEFAULT 1 REFERENCES bag_statuses(id),
    CONSTRAINT positive_height CHECK (height > 0 AND height < 'Infinity'::numeric),
    CONSTRAINT positive_length CHECK (length > 0 AND length < 'Infinity'::numeric),
    CONSTRAINT positive_mass CHECK (mass > 0 AND mass < 'Infinity'::numeric),
    CONSTRAINT positive_width CHECK (width > 0 AND width < 'Infinity'::numeric),
    CONSTRAINT nonblank_tag CHECK (length(btrim(tag)) > 0),
    CONSTRAINT fk_bags_flight_id_flights FOREIGN KEY (flight_id)
        REFERENCES flights (id) ON DELETE RESTRICT,
    CONSTRAINT fk_bags_passenger_id_passengers FOREIGN KEY (passenger_id)
        REFERENCES passengers (id) ON DELETE RESTRICT
);

CREATE INDEX ix_bags_flight_status ON bags (flight_id, status_id);
CREATE INDEX ix_bags_passenger_id ON bags (passenger_id);

CREATE TABLE bag_operations (
    id SERIAL PRIMARY KEY,
    bag_id INTEGER NOT NULL,
    flight_id INTEGER NOT NULL,
    actor_id INTEGER NOT NULL,
    actor_name VARCHAR(160) NOT NULL,
    kind VARCHAR(12) NOT NULL,
    city VARCHAR(80) NOT NULL,
    happened_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
    CONSTRAINT valid_operation CHECK (kind IN ('registered', 'loaded', 'unloaded', 'issued')),
    CONSTRAINT fk_bag_operations_actor_id_users FOREIGN KEY (actor_id)
        REFERENCES users (id) ON DELETE RESTRICT,
    CONSTRAINT fk_bag_operations_bag_id_bags FOREIGN KEY (bag_id)
        REFERENCES bags (id) ON DELETE RESTRICT,
    CONSTRAINT fk_bag_operations_flight_id_flights FOREIGN KEY (flight_id)
        REFERENCES flights (id) ON DELETE RESTRICT
);

CREATE UNIQUE INDEX uq_bag_operation ON bag_operations (bag_id, kind);

CREATE TABLE problems (
    id SERIAL PRIMARY KEY,
    bag_id INTEGER NOT NULL,
    kind VARCHAR(12) NOT NULL,
    description TEXT NOT NULL,
    actor_id INTEGER NOT NULL,
    actor_name VARCHAR(160) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
    resolved_at TIMESTAMP WITH TIME ZONE,
    resolved_by INTEGER,
    resolver_name VARCHAR(160),
    resolution TEXT,
    CONSTRAINT valid_problem_kind CHECK (kind IN ('delay', 'loss', 'damage')),
    CONSTRAINT valid_resolution CHECK (
        (resolved_at IS NULL AND resolved_by IS NULL AND resolver_name IS NULL AND resolution IS NULL)
        OR
        (resolved_at IS NOT NULL AND resolved_by IS NOT NULL AND resolver_name IS NOT NULL
         AND resolution IS NOT NULL AND length(btrim(resolution)) > 0)
    ),
    CONSTRAINT nonblank_description CHECK (length(btrim(description)) > 0),
    CONSTRAINT fk_problems_actor_id_users FOREIGN KEY (actor_id)
        REFERENCES users (id) ON DELETE RESTRICT,
    CONSTRAINT fk_problems_bag_id_bags FOREIGN KEY (bag_id)
        REFERENCES bags (id) ON DELETE RESTRICT,
    CONSTRAINT fk_problems_resolved_by_users FOREIGN KEY (resolved_by)
        REFERENCES users (id) ON DELETE RESTRICT
);

CREATE INDEX ix_problems_bag_id ON problems (bag_id);
CREATE INDEX ix_problems_created_at ON problems (created_at);

COMMIT;
