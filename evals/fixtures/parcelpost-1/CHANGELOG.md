# Changelog

## 1.9.0
- Settings: DB_URL is now DATABASE_URL, SECRET is now APP_SECRET_KEY, CARRIER_TOKEN is now CARRIER_API_TOKEN.
- New: python -m parcelpost.migrate must run before the app starts; the app refuses to start with pending migrations.
