insert into shop.customers (email, full_name, country, created_at)
select 'user' || g || '@example.com', 'Customer ' || g, case when random() < 0.9 then 'RU' when random() < 0.5 then 'KZ' else 'BY' end, now() - random() * interval '1000 days'
from generate_series(1, 100000) g;

insert into shop.products (name, category, price)
select 'Product ' || g, 'cat_' || (g % 20), random() * 5000 + 50
from generate_series(1, 10000) g;

insert into shop.orders (customer_id, status, created_at)
select floor(random() * 100000) + 1, case when r < 0.8 then 'delivered' when r < 0.95 then 'shipped' when r < 0.99 then 'new' else 'cancelled' end, now() - random() * interval '730 days'
from (select random() r from generate_series(1, 1000000)) s;

insert into shop.order_items (order_id, product_id, qty, price)
select o.id, floor(random() * 10000) + 1, floor(random() * 5) + 1, random() * 5000 + 50
from shop.orders o, generate_series(1, 3);

update shop.orders o set total = s.sum_total
from (select order_id, sum(qty * price) sum_total from shop.order_items group by order_id) s
where s.order_id = o.id;

analyze