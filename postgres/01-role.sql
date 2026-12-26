-- Executed once as the database owner. The password comes from the DB container.
\set ON_ERROR_STOP on
\getenv password RELAY_DB_PASSWORD
CREATE ROLE relay WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION PASSWORD :'password';
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT CONNECT,CREATE ON DATABASE relay TO relay;
