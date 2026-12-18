import re

# все шаги плана одним списком (план — это дерево, у шага могут быть вложенные "Plans")
def walk(node):
    nodes = [node]
    for child in node.get("Plans", []):
        nodes = nodes + walk(child)
    return nodes


# "Actual Rows" в плане — на один проход, а проходов (процессов) может быть несколько
def found_rows(node):
    return node.get("Actual Rows", 0) * node.get("Actual Loops", 1)

def removed_rows(node):
    return node.get("Rows Removed by Filter", 0) * node.get("Actual Loops", 1)

def expected_rows(node):
    return node.get("Plan Rows", 0) * node.get("Actual Loops", 1)


# Правило 1. Полный перебор большой таблицы ради нескольких строк -> нужен индекс
def rule_missing_index(plan, has_index):
    result = []
    for node in walk(plan):
        if node.get("Node Type") != "Seq Scan" or "Filter" not in node:
            continue
        found = found_rows(node)
        removed = removed_rows(node)
        if removed < 10000:
            continue  # таблица маленькая, перебрать её не страшно
        if found / (found + removed) > 0.05:
            continue  # условие оставляет больше 5% строк, индекс почти не поможет
        if re.search(r"\w+\(\w+\)", node["Filter"]):
            continue  # функция над столбцом — это правило 2
        table = node["Relation Name"]
        m = re.search(r"\((\w+) =", node["Filter"])
        if not m:
            continue
        column = m.group(1)
        if has_index(table, column):
            continue
        result.append({
            "rule": "Нет индекса",
            "severity": "high",
            "message": f"Таблица {table} читается целиком (Seq Scan): просмотрено {found + removed:.0f} строк, "
                       f"нужно только {found:.0f}. Индекс по {column} позволит сразу найти нужные строки.",
            "fix_sql": f"create index on shop.{table} ({column});",
        })
    return result


# Правило 2. Функция над столбцом (lower(email)) -> обычный индекс не работает
def rule_function_on_column(plan, has_index):
    result = []
    for node in walk(plan):
        if node.get("Node Type") != "Seq Scan" or "Filter" not in node:
            continue
        if removed_rows(node) < 10000:
            continue
        m = re.search(r"(\w+)\((\w+)\)", node["Filter"])
        if not m:
            continue
        expr = m.group(0)  # например lower(email)
        table = node["Relation Name"]
        if has_index(table, expr):
            continue
        result.append({
            "rule": "Функция над столбцом",
            "severity": "high",
            "message": f"В условии к {table} столбец обёрнут в функцию {expr}. Обычный индекс хранит исходные "
                       f"значения, поэтому база перебирает все строки (отброшено {removed_rows(node):.0f}). "
                       f"Нужен индекс по выражению {expr}.",
            "fix_sql": f"create index on shop.{table} (({expr}));",
        })
    return result


# Правило 3. Сортировка или группировка не влезла в память (work_mem) и ушла на диск
def rule_disk_spill(plan, has_index):
    need_kb = 0
    for node in walk(plan):
        loops = node.get("Actual Loops", 1)
        if node.get("Sort Space Type") == "Disk":
            need_kb = max(need_kb, node.get("Sort Space Used", 0) * 2 * loops)
        if node.get("HashAgg Batches", 1) > 1:
            need_kb = max(need_kb, (node.get("Peak Memory Usage", 0) + node.get("Disk Usage", 0)) * loops)
    if need_kb == 0:
        return []
    mb = 8
    while mb * 1024 < need_kb:
        mb = mb * 2
    return [{
        "rule": "Нехватка памяти (work_mem)",
        "severity": "medium",
        "message": f"Сортировка или группировка не поместилась в work_mem и записала данные на диск. "
                   f"Нужно примерно {need_kb / 1024:.0f} МБ. Увеличьте work_mem только для этого запроса. "
                   f"Это гипотеза: проверьте замером, база может отказаться от параллельного плана.",
        "fix_sql": f"set local work_mem = '{mb}MB';",
    }]


# Правило 4. Планировщик сильно ошибся в числе строк -> устарела статистика
def rule_bad_estimate(plan, has_index):
    for node in walk(plan):
        if "Relation Name" not in node:
            continue
        expected = expected_rows(node)
        found = found_rows(node)
        big = max(expected, found)
        small = max(min(expected, found), 1)
        if big >= 1000 and big / small >= 10:
            table = node["Relation Name"]
            return [{
                "rule": "Ошибка оценки строк",
                "severity": "medium",
                "message": f"Планировщик ожидал {expected:.0f} строк из {table}, а получил {found:.0f}. "
                           f"Из-за этого он мог выбрать плохой план. Обычно причина — устаревшая статистика.",
                "fix_sql": f"analyze shop.{table};",
            }]
    return []


# Правило 5 (по статистике, а не по плану). Быстрый запрос, но вызван сотни раз -> N+1
def rule_n_plus_one(query, calls, mean_ms):
    if calls >= 200 and mean_ms < 1 and query.lower().startswith("select"):
        return [{
            "rule": "Похоже на N+1",
            "severity": "medium",
            "message": f"Запрос выполнен {calls} раз, в среднем за {mean_ms:.2f} мс. Похоже, приложение "
                       f"запрашивает записи по одной в цикле. Лучше получить всё одним запросом (where id = any(...) или join).",
            "fix_sql": None,
        }]
    return []


PLAN_RULES = [rule_missing_index, rule_function_on_column, rule_disk_spill, rule_bad_estimate]