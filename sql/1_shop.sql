create extension if not exists pg_stat_statements;

create schema shop;

create table shop.customers (
id serial primary key,
email text not null,
full_name text not null,
country text not null,
created_at timestamptz not null
);

create table shop.products (
id serial primary key,
name text not null,
category text not null,
price numeric(10,2) not null
);

create table shop.orders (
id bigserial primary key,
customer_id int not null references shop.customers(id),
status text not null,
created_at timestamptz not null,
total numeric(12,2) not null default 0
);

create table shop.order_items (
id bigserial primary key,
order_id bigint not null references shop.orders(id),
product_id int not null references shop.products(id),
qty int not null,
price numeric(10,2) not null
)