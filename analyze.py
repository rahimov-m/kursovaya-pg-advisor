import psycopg
from rules import PLAN_RULES, rule_n_plus_one

DB = "postgresql://postgres:postgres@localhost:5433/shop"

conn = psycopg.connect(DB, autocommit=True)


# есть ли уже индекс по этому столбцу или выражению
def has_index(table, expr):
    rows = conn.execute("select indexdef from pg_indexes where schemaname = 'shop' and tablename = %s", (table,)).fetchall()
    for r in rows:
        if "(" + expr + ")" in r[0]:
            return True
    return False


def save(queryid, rec):
    conn.execute(
        "insert into profiler.recommendations (queryid, rule, severity, message, fix_sql) values (%s, %s, %s, %s, %s)",
        (queryid, rec["rule"], rec["severity"], rec["message"], rec["fix_sql"]))


# советы каждый раз пересчитываем заново
conn.execute("delete from profiler.recommendations")
seen = []

# 1. правила по планам: для каждого запроса берём его самый свежий план
plans = conn.execute("""
select distinct on (queryid) queryid, plan
from profiler.plans
where queryid is not null and query_text ilike 'select%'
order by queryid, logged_at desc
""").fetchall()
for queryid, plan in plans:
    for rule in PLAN_RULES:
        for rec in rule(plan, has_index):
            if rec["fix_sql"] in seen:
                continue  # такой же совет уже есть (тот же запрос, запущенный из pgAdmin)
            seen.append(rec["fix_sql"])
            save(queryid, rec)

# 2. правило по статистике последнего снимка
stats = conn.execute("""
select queryid, query, calls, mean_ms
from profiler.query_stats
where taken_at = (select max(taken_at) from profiler.query_stats)
""").fetchall()
for queryid, query, calls, mean_ms in stats:
    for rec in rule_n_plus_one(query, calls, mean_ms):
        save(queryid, rec)

# печатаем результат
rows = conn.execute("select severity, rule, message, fix_sql from profiler.recommendations order by severity = 'high' desc, id").fetchall()
print("Найдено проблем:", len(rows))
for r in rows:
    print()
    print("[" + r[0] + "]", r[1])
    print("  ", r[2])
    if r[3]:
        print("   исправление:", r[3])
conn.close()