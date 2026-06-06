-- Runs once on first Postgres startup (empty data dir).
-- POSTGRES_DB creates the `evolution` database for Evolution API; here we add a
-- separate `loanbot` database for our own application data.
SELECT 'CREATE DATABASE loanbot'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'loanbot')\gexec
