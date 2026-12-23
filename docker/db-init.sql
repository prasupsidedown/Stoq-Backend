-- Meniru role dan schema bawaan Supabase supaya migrasi yang sama jalan di lokal,
-- test, dan project Supabase. File ini TIDAK dijalankan di Supabase.
do $$
begin
  if not exists (select from pg_roles where rolname = 'anon') then
    create role anon nologin noinherit;
  end if;
  if not exists (select from pg_roles where rolname = 'authenticated') then
    create role authenticated nologin noinherit;
  end if;
  if not exists (select from pg_roles where rolname = 'service_role') then
    create role service_role nologin noinherit bypassrls;
  end if;
  if not exists (select from pg_roles where rolname = 'supabase_auth_admin') then
    create role supabase_auth_admin login noinherit createrole;
  end if;
end $$;

create schema if not exists auth authorization supabase_auth_admin;
alter role supabase_auth_admin set search_path = auth;
grant usage on schema public to anon, authenticated, service_role;
-- Supabase memberi akses tabel public ke role ini secara default; migrasi harus mencabutnya.
alter default privileges in schema public grant all on tables to anon, authenticated, service_role;
