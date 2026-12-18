import random
import psycopg

DB = "postgresql://postgres:postgres@localhost:5433/shop"

conn = psycopg.connect(DB, autocommit=True)

# числа передаём строкой (str), чтобы PostgreSQL сам понял тип по столбцу,
# иначе один и тот же запрос получает разные queryid

print("1. заказы клиента (нет индекса на customer_id)")
for i in range(10):
    conn.execute("select * from shop.orders where customer_id = %s", (str(random.randint(1, 100000)),)).fetchall()

print("2. поиск клиента по email без учёта регистра (функция lower)")
for i in range(10):
    email = "USER" + str(random.randint(1, 100000)) + "@example.com"
    conn.execute("select * from shop.customers where lower(email) = lower(%s)", (email,)).fetchall()

print("3. топ клиентов по сумме покупок (сортировка не влезает в память)")
for i in range(3):
    conn.execute("select customer_id, sum(total) spent from shop.orders group by customer_id order by spent desc limit 10").fetchall()

print("4. N+1: по запросу на каждого клиента")
orders = conn.execute("select id, customer_id from shop.orders where id <= 500").fetchall()
for o in orders:
    conn.execute("select * from shop.customers where id = %s", (str(o[1]),)).fetchone()

print("5. устаревшая статистика: вставили много строк и сразу ищем")
with conn.transaction(force_rollback=True):
    conn.execute("insert into shop.orders (customer_id, status, created_at) select floor(random() * 100000) + 1, 'returned', now() from generate_series(1, 200000)")
    conn.execute("select o.id, c.email from shop.orders o join shop.customers c on c.id = o.customer_id where o.status = 'returned'").fetchall()

print("готово")
conn.close()