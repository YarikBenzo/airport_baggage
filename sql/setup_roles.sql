CREATE ROLE baggage_owner LOGIN PASSWORD 'owner123';
CREATE ROLE baggage_app LOGIN NOINHERIT PASSWORD 'app123';
CREATE ROLE baggage_employee NOLOGIN;
CREATE ROLE baggage_admin NOLOGIN;
GRANT baggage_employee, baggage_admin TO baggage_app;
