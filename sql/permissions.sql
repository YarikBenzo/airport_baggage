-- Настройка прав приложения.
-- Роли baggage_app, baggage_employee и baggage_admin должны быть созданы заранее
-- скриптом setup_roles.sql. Выполнять в базе airport_baggage от владельца БД.

REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO baggage_app, baggage_employee, baggage_admin;

REVOKE ALL ON TABLE users, audit_log, planes, flights, passengers, bags, problems, bag_operations FROM PUBLIC;

GRANT SELECT ON users TO baggage_app;
GRANT INSERT ON audit_log TO baggage_app;
GRANT USAGE ON SEQUENCE audit_log_id_seq TO baggage_app;

GRANT SELECT ON planes, flights, passengers, bags, problems, bag_operations TO baggage_employee, baggage_admin;
GRANT SELECT ON users, audit_log TO baggage_admin;
GRANT INSERT, UPDATE ON passengers, bags TO baggage_employee, baggage_admin;
GRANT INSERT ON problems, bag_operations, audit_log TO baggage_employee, baggage_admin;
GRANT UPDATE (resolution, resolved_at, resolved_by, resolver_name) ON problems TO baggage_employee, baggage_admin;
GRANT UPDATE (status_id) ON flights TO baggage_employee;
GRANT INSERT, UPDATE ON users, planes, flights TO baggage_admin;
GRANT USAGE ON SEQUENCE passengers_id_seq, bags_id_seq, problems_id_seq, bag_operations_id_seq, audit_log_id_seq TO baggage_employee, baggage_admin;
GRANT USAGE ON SEQUENCE users_id_seq, planes_id_seq, flights_id_seq TO baggage_admin;

REVOKE UPDATE, DELETE, TRUNCATE ON audit_log, bag_operations FROM baggage_app, baggage_employee, baggage_admin;

GRANT SELECT ON roles TO baggage_app, baggage_employee, baggage_admin;
GRANT SELECT ON flight_statuses, bag_statuses, plane_models TO baggage_employee, baggage_admin;
GRANT INSERT ON plane_models TO baggage_admin;
GRANT USAGE ON SEQUENCE plane_models_id_seq TO baggage_admin;
