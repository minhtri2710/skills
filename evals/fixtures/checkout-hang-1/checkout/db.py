import psycopg

POOL_SIZE = 4


def conn():
    return psycopg.connect("postgresql://checkout@db.internal/shop")
