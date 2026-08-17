import redis
import json
from pprint import pprint

# ========= CONFIG =========
REDIS_HOST = "amore-aims-odoo-valkey-7zokz0.serverless.apse1.cache.amazonaws.com"
REDIS_PORT = 6379
REDIS_PASSWORD = None
REDIS_DB = None  # None = scan all DBs, or set e.g. 0
USE_URL = None   # example: "redis://:password@localhost:6379/0"
# =========================


def get_redis_client(db=0):
    if USE_URL:
        return redis.Redis.from_url(USE_URL, decode_responses=True)
    return redis.Redis(
        host=REDIS_HOST,
        port=REDIS_PORT,
        password=REDIS_PASSWORD,
        ssl=True,
        db=db,
        decode_responses=True,
    )


def try_parse_json(value):
    if not isinstance(value, str):
        return value
    try:
        return json.loads(value)
    except Exception:
        return value


def read_key(client, key):
    key_type = client.type(key)

    if key_type == "string":
        return client.get(key)

    elif key_type == "hash":
        return client.hgetall(key)

    elif key_type == "list":
        return client.lrange(key, 0, -1)

    elif key_type == "set":
        return list(client.smembers(key))

    elif key_type == "zset":
        return client.zrange(key, 0, -1, withscores=True)

    else:
        return f"[Unsupported type: {key_type}]"


def scan_db(db_index):
    print(f"\n{'=' * 80}")
    print(f"Checking Redis DB {db_index}")
    print(f"{'=' * 80}")

    client = get_redis_client(db=db_index)

    try:
        print("PING:", client.ping())
    except Exception as e:
        print(f"Cannot connect to DB {db_index}: {e}")
        return

    try:
        dbsize = client.dbsize()
        print("DBSIZE:", dbsize)
    except Exception as e:
        print(f"Cannot read DBSIZE for DB {db_index}: {e}")
        return

    if dbsize == 0:
        print("No keys found.")
        return

    cursor = 0
    found_any = False

    while True:
        cursor, keys = client.scan(cursor=cursor, count=100)

        for key in keys:
            found_any = True
            try:
                key_type = client.type(key)
                ttl = client.ttl(key)
                value = read_key(client, key)
                value = try_parse_json(value)

                print(f"\nKey: {key}")
                print(f"Type: {key_type}")
                print(f"TTL : {ttl}")
                print("Value:")
                pprint(value, width=120)

            except Exception as e:
                print(f"\nKey: {key}")
                print(f"Error reading key: {e}")

        if cursor == 0:
            break

    if not found_any:
        print("No keys returned by SCAN.")


def detect_max_dbs():
    client = get_redis_client(db=0)
    try:
        config = client.config_get("databases")
        return int(config.get("databases", 16))
    except Exception:
        return 16


if __name__ == "__main__":
    if REDIS_DB is not None:
        scan_db(REDIS_DB)
    else:
        max_dbs = detect_max_dbs()
        for db_index in range(max_dbs):
            scan_db(db_index)