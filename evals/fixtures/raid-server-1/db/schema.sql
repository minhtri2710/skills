CREATE TABLE rooms (id SERIAL PRIMARY KEY, status TEXT NOT NULL, created_at TIMESTAMPTZ DEFAULT now());
CREATE TABLE players (id SERIAL PRIMARY KEY, room_id INT REFERENCES rooms(id), name TEXT);
CREATE TABLE inputs (id BIGSERIAL PRIMARY KEY, room_id INT, player_id INT, seq INT, move JSONB, action TEXT,
                     received_at TIMESTAMPTZ DEFAULT now());
CREATE TABLE room_state (room_id INT PRIMARY KEY REFERENCES rooms(id), state JSONB NOT NULL, tick BIGINT DEFAULT 0);
