import os
import subprocess
import sys
import psycopg
import streamlit as st

DB = "postgresql://postgres:postgres@localhost:5433/shop"


def query(sql):
    with psycopg.connect(DB, autocommit=True) as conn:
        return conn.execute(sql).fetchall()


# запускаем наши программы (workload.py, collect.py, analyze.py) и показываем, что они напечатали
def run(script):
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    result = subprocess.run([sys.executable, script], capture_output=True, text=True, encoding="utf-8", env=env)
    st.code(result.stdout + result.stderr)


st.set_page_config(page_title="Анализ медленных запросов", layout="wide")
st.title("Анализ медленных запросов PostgreSQL")
st.caption("pg_stat_statements показывает, КАКИЕ запросы медленные, auto_explain — ПОЧЕМУ. Правила превращают это в советы.")

with st.sidebar:
    st.header("Действия")
    if st.button("1. Запустить нагрузку"):
        with st.spinner("Выполняются запросы магазина..."):
            run("workload.py")
    if st.button("2. Собрать данные"):
        with st.spinner("Собираю статистику и планы..."):
            run("collect.py")
    if st.button("3. Найти проблемы"):
        with st.spinner("Проверяю правила..."):
            run("analyze.py")

tab1, tab2, tab3 = st.tabs(["Рекомендации", "Запросы", "До / после"])

with tab1:
    recs = query("select id, severity, rule, message, fix_sql from profiler.recommendations order by severity = 'high' desc, id")
    st.metric("Найдено проблем", len(recs))
    for r in recs:
        if r[1] == "high":
            icon = "🔴"
        else:
            icon = "🟡"
        with st.container(border=True):
            st.subheader(icon + " " + r[2])
            st.write(r[3])
            if r[4]:
                st.code(r[4], language="sql")
                if r[4].startswith("create index") or r[4].startswith("analyze"):
                    if st.button("Применить", key=r[0]):
                        with psycopg.connect(DB, autocommit=True) as conn:
                            conn.execute(r[4])
                        st.success("Выполнено. Запустите нагрузку, сбор и анализ заново, чтобы проверить.")
                else:
                    st.caption("Это исправление делается в коде приложения.")
            else:
                st.caption("Это исправление делается в коде приложения.")

with tab2:
    rows = query("""
    select calls, mean_ms, total_ms, query from profiler.query_stats
    where taken_at = (select max(taken_at) from profiler.query_stats)
    order by total_ms desc
    """)
    table = []
    for r in rows:
        table.append({"Вызовов": r[0], "Среднее, мс": round(r[1], 2), "Всего, мс": round(r[2]), "Запрос": r[3]})
    st.dataframe(table)

with tab3:
    rows = query("""
    select b.scenario, b.median_ms, a.median_ms from profiler.bench b
    join profiler.bench a on a.scenario = b.scenario and a.label = 'after'
    where b.label = 'before'
    """)
    table = []
    for r in rows:
        table.append({"Сценарий": r[0], "До, мс": round(r[1], 1), "После, мс": round(r[2], 1), "Ускорение": round(r[1] / r[2], 1)})
    table.sort(key=lambda x: x["Ускорение"], reverse=True)
    st.dataframe(table)
    for t in table:
        if t["Ускорение"] < 1:
            st.warning(t["Сценарий"] + ": стало медленнее. Рекомендация — это гипотеза, её нужно проверять замером.")
            