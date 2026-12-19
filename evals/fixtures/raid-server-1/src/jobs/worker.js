const queue = require("./queue");
const db = require("../db");
const { step } = require("../game/rules");

queue.process("apply-input", 8, async (job) => {
  const { room, player, seq } = job.data;
  const { rows } = await db.query("SELECT * FROM inputs WHERE room_id = $1 AND player_id = $2 AND seq = $3", [room, player, seq]);
  const state = (await db.query("SELECT state FROM room_state WHERE room_id = $1", [room])).rows[0].state;
  await db.query("UPDATE room_state SET state = $2 WHERE room_id = $1", [room, step(state, rows[0])]);
});

queue.process("tick", 1, async (job) => {
  const active = await db.query("SELECT id FROM rooms WHERE status = 'playing'");
  for (const r of active.rows) {
    const s = (await db.query("SELECT state, tick FROM room_state WHERE room_id = $1", [r.id])).rows[0];
    await db.query("UPDATE room_state SET state = $2, tick = $3 WHERE room_id = $1", [r.id, step(s.state, null), s.tick + 1]);
  }
});

queue.add("tick", {}, { repeat: { every: 250 } });
