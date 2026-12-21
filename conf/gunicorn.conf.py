"""Gunicorn settings (`gunicorn -c conf/gunicorn.conf.py conf.wsgi:application`).

Threaded workers + a long timeout, so a slow upload of a big file (data import)
neither gets killed nor blocks the other requests.
"""

import os


def env_int(name: str, default: int) -> int:
    try:
        value = int(os.environ.get(name, ""))
    except ValueError:
        return default
    return value if value > 0 else default


bind = os.environ.get("GUNICORN_BIND", "0.0.0.0:8000")
worker_class = "gthread"
workers = env_int("WEB_CONCURRENCY", 2)
threads = env_int("GUNICORN_THREADS", 4)
timeout = env_int("GUNICORN_TIMEOUT", 600)
