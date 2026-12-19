from parcelpost import settings
from parcelpost.db import check_schema_version


def main():
    check_schema_version(settings.DATABASE_URL)  # refuses to start if migrations are pending
    from parcelpost.http import serve
    serve(secret=settings.APP_SECRET_KEY)


if __name__ == "__main__":
    main()
