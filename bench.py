import random
import statistics
import sys
import time
import psycopg

DB = "postgresql://postgres:postgres@localhost:5433/shop"

label = sys.argv[1]  # before или after
fixed = label == "after"
conn = psycopg.connect(DB, autocommit=True)


def timer(sql, params=None):
    start = time.perf_counter()
    conn.execute(sql, params).fetchall()
    return (time.perf_counter() - start) * 1000


def missing_index():
    return timer("select * from shop.orders where customer_id = %s", (str(random.randint(1, 100000)),))


def function_on_column():
    email = "USER" + str(random.randint(1, 100000)) + "@example.com"
    return timer("select * from shop.customers where lower(email) = lower(%s)", (email,))


def disk_sort():
    with conn.transaction():
        if fixed:
            conn.execute("set local work_mem = '64MB'")  # совет системы
        return timer("select customer_id, sum(total) spent from shop.orders group by customer_id order by spent desc limit 10")


def n_plus_one():
    start = time.perf_counter()
    orders = conn.execute("select id, customer_id from shop.orders where id <= 500").fetchall()
    ids = [o[1] for o in orders]
    if fixed:
        conn.execute("select * from shop.customers where id = any(%s)", (ids,)).fetchall()  # один запрос
    else:
        for i in ids:
            conn.execute("select * from shop.customers where id = %s", (str(i),)).fetchone()
    return (time.perf_counter() - start) * 1000


def stale_statistics():
    with conn.transaction(force_rollback=True):
        conn.execute("insert into shop.orders (customer_id, status, created_at) select floor(random() * 100000) + 1, 'returned', now() from generate_series(1, 200000)")
        if fixed:
            conn.execute("analyze shop.orders")  # совет системы
        return timer("select o.id, c.email from shop.orders o join shop.customers c on c.id = o.customer_id where o.status = 'returned'")


scenarios = {
    "missing_index": (missing_index, 5),
    "function_on_column": (function_on_column, 5),
    "disk_sort": (disk_sort, 5),
    "n_plus_one": (n_plus_one, 5),
    "stale_statistics": (stale_statistics, 3),
}

conn.execute("delete from profiler.bench where label = %s", (label,))
print("замер:", label)
for name in scenarios:
    func, times = scenarios[name]
    func()  # прогрев: первый запуск читает с диска, его не считаем
    results = []
    for i in range(times):
        results.append(func())
    med = statistics.median(results)
    conn.execute("insert into profiler.bench (label, scenario, median_ms) values (%s, %s, %s)", (label, name, med))
    print(f"  {name:20} медиана {med:8.1f} мс")
conn.close()