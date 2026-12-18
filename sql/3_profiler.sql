create schema profiler;

create table profiler.query_stats (
id serial primary key,
taken_at timestamptz default now(),
queryid bigint,
query text,
calls bigint,
total_ms float,
mean_ms float
);

create table profiler.plans (
id serial primary key,
logged_at timestamptz,
queryid bigint,
duration_ms float,
query_text text,
plan jsonb
);

create table profiler.recommendations (
id serial primary key,
created_at timestamptz default now(),
queryid bigint,
rule text,
severity text,
message text,
fix_sql text
);

create table profiler.bench (
label text,
scenario text,
median_ms float,
measured_at timestamptz default now()
)