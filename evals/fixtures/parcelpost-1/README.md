# Parcelpost

Shipping label service.

## Setup

1. Install Python 3.11 and Postgres 15.
2. Copy .env.example to .env and set:
   - DB_URL: Postgres connection string
   - SECRET: random string used to sign sessions
   - CARRIER_TOKEN: API token for the label carrier
3. Install dependencies: pip install -r requirements.txt
4. Start the app: python -m parcelpost.app

## Usage

POST /labels with a shipment to get a label PDF.
