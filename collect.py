import json
import re
import psycopg

DB = "postgresql://postgres:postgres@localhost:5433/shop"


# 1. снимок статистики из pg_stat_statements
def collect_stats(conn):
    conn.execute("""
    insert into profiler.query_stats (queryid, query, calls, total_ms, mean_ms)
    select queryid, query, calls, total_exec_time, mean_exec_time
    from pg_stat_statements
    where query not like '%pg_catalog%'
    and query not like '%pg_stat_statements%'
    and query not like '%profiler%'
    and query not like '%pg_read_file%'
    and query not like '%pg_ls_logdir%'
    and query not like 'BEGIN%'
    and query not like 'COMMIT%'
    and query not like 'ROLLBACK%'
    """)


# 2. планы медленных запросов из лога auto_explain
def collect_plans(conn):
    conn.execute("truncate profiler.plans")
    count = 0
    files = conn.execute("select name from pg_ls_logdir() where name like '%.json' order by name").fetchall()
    for f in files:
        text = conn.execute("select pg_read_file(%s)", ("log/" + f[0],)).fetchone()[0]
        for line in text.splitlines():
            if "plan:" not in line:
                continue
            record = json.loads(line)
            m = re.match(r"duration: ([\d.]+) ms\s+plan:\n(.*)", record["message"], re.S)
            if not m:
                continue
            explain = json.loads(m.group(2))
            query = explain["Query Text"]
            if "profiler" in query or "pg_read_file" in query:
                continue
            queryid = record.get("query_id")
            if queryid == 0:
                queryid = None
            conn.execute(
                "insert into profiler.plans (logged_at, queryid, duration_ms, query_text, plan) "
                "values (cast(%s as timestamptz), %s, %s, %s, cast(%s as jsonb))",
                (record["timestamp"], queryid, float(m.group(1)), query, json.dumps(explain["Plan"])))
            count = count + 1
    return count


if __name__ == "__main__":
    conn = psycopg.connect(DB, autocommit=True)
    collect_stats(conn)
    n = collect_plans(conn)
    print("статистика сохранена, планов найдено:", n)

    rows = conn.execute("""
    select s.calls, round(s.mean_ms) avg_ms, count(p.id) plans, s.query
    from profiler.query_stats s
    left join profiler.plans p on p.queryid = s.queryid
    where s.taken_at = (select max(taken_at) from profiler.query_stats)
    group by s.calls, s.mean_ms, s.total_ms, s.query
    order by s.total_ms desc
    """).fetchall()
    for r in rows:
        print(r)
    conn.close()