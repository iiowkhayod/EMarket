"""Explicit, read-only MySQL connectivity check; no SQL supplied by users."""
import os
from pathlib import Path
import ssl
import sys

ROOT = Path(__file__).resolve().parents[2]
KEYS = ("MARKET_MYSQL_HOST", "MARKET_MYSQL_PORT", "MARKET_MYSQL_DATABASE",
        "MARKET_MYSQL_USER", "MARKET_MYSQL_PASSWORD")
OPTIONAL_KEYS = ("charset", "MARKET_MYSQL_TLS_CA")


def config(path=ROOT / ".env"):
    values = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            key, separator, value = line.partition("=")
            key = key.strip()
            if not separator or key not in (*KEYS, *OPTIONAL_KEYS) or key in values:
                raise ValueError("配置文件含未知、重复或无效配置项")
            # Literal values: do not interpolate or interpret shell syntax.
            values[key] = value.strip()
    values.update({key: os.environ[key] for key in (*KEYS, *OPTIONAL_KEYS) if key in os.environ})
    missing = [key for key in KEYS if not values.get(key)]
    if missing:
        raise ValueError("缺少配置项: " + ", ".join(missing))
    try:
        port = int(values["MARKET_MYSQL_PORT"])
        if not 1 <= port <= 65535:
            raise ValueError
    except ValueError:
        raise ValueError("端口必须是 1–65535 的整数") from None
    if values["MARKET_MYSQL_USER"].casefold() == "root":
        raise ValueError("请使用独立只读账号，不使用 root")
    return values, port


def connect(values, port, driver):
    ca = values.get("MARKET_MYSQL_TLS_CA") or None
    options = {"ssl": ssl.create_default_context(cafile=ca)} if ca else {}
    return driver.connect(host=values["MARKET_MYSQL_HOST"], port=port,
                          user=values["MARKET_MYSQL_USER"], password=values["MARKET_MYSQL_PASSWORD"],
                          database=values["MARKET_MYSQL_DATABASE"], charset='utf8mb4',
                          connect_timeout=8, read_timeout=20, write_timeout=8,
                          autocommit=False, local_infile=False, **options)


def check(values, port, driver):
    conn = connect(values, port, driver)
    try:
        with conn.cursor() as cursor:
            cursor.execute("SET TRANSACTION READ ONLY")
            cursor.execute("SELECT 1")
            return cursor.fetchone()[0] == 1
    finally:
        conn.close()


def main():
    try:
        values, port = config()
    except (OSError, UnicodeError, ValueError) as exc:
        message = type(exc).__name__ if isinstance(exc, (OSError, UnicodeError)) else str(exc)
        print("配置错误：", message, file=sys.stderr)
        return 2
    try:
        import pymysql
    except ImportError:
        print("缺少依赖：请安装 backend/requirements-mysql.txt", file=sys.stderr)
        return 2
    try:
        if not check(values, port, pymysql):
            print("连接检查未返回预期结果", file=sys.stderr)
            return 1
    except Exception as exc:
        # Never print driver messages, which may contain credentials or host details.
        code = exc.args[0] if exc.args and isinstance(exc.args[0], int) else None
        suffix = "（错误码 " + str(code) + "）" if code is not None else ""
        print("连接检查失败：" + type(exc).__name__ + suffix + "。请检查连接、TLS 证书和账号权限。", file=sys.stderr)
        return 1
    print("连接检查通过。账号权限仍需由数据库管理员核验。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
