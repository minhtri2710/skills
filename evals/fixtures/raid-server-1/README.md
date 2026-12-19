# Cobalt Raid server

Backend for Cobalt Raid, a co-op action game. Up to four players join a raid room and fight
waves of enemies together. Clients send their inputs about 20 times a second and render the
shared room state they get back.

## Architecture

- REST API (Express) for rooms, players and inputs
- Postgres holds rooms, players, inputs and the current room state
- A Bull job queue (Redis) runs the game logic: every input enqueues an apply-input job,
  and a repeating tick job advances each active room every 250 ms
- Clients poll GET /rooms/:id/state every 100 ms

## Running locally

    docker compose up -d postgres redis
    npm install
    npm run dev        # API on :8080
    npm run worker     # queue workers
