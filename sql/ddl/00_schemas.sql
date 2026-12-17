-- Camadas do lakehouse (spec §2). Idempotente: pode rodar mais de uma vez.
create schema if not exists bronze;
create schema if not exists silver;
create schema if not exists gold;
