import os


def read_env(path):
    values = {}
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip()
    return values


env = read_env(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))
password = os.environ.get("POSTGRES_PASSWORD") or env.get("POSTGRES_PASSWORD")
if not password:
    raise SystemExit("Нет пароля: создайте файл .env по образцу .env.example")

DB = f"postgresql://postgres:{password}@localhost:5433/shop"