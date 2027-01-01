"""Never inherit an application or DDL database URL from the developer's env."""
import os

os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///:memory:"
os.environ["DATABASE_URL_UNPOOLED"] = ""
