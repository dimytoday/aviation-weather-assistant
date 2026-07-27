-- Runs only on the very first initialisation of the Postgres data volume
-- (mounted into /docker-entrypoint-initdb.d/). Creates the test database next
-- to the main one that POSTGRES_DB creates. tests/conftest.py also creates it
-- on demand, so this is a convenience for the compose setup, not a hard
-- requirement. Schema inside it is managed by conftest.py, not here.
CREATE DATABASE aviation_weather_test;
