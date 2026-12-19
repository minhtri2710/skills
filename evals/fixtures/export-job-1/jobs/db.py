import psycopg2


def connect(dsn):
    conn = psycopg2.connect(dsn, connect_timeout=5)
    conn.set_session(readonly=True, autocommit=True)
    return conn
