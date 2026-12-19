const router = require("express").Router({ mergeParams: true });
const db = require("../../db");
const queue = require("../../jobs/queue");

// Each input is stored, then applied by a worker.
router.post("/", async (req, res) => {
  const { player, seq, move, action } = req.body;
  await db.query(
    "INSERT INTO inputs (room_id, player_id, seq, move, action) VALUES ($1, $2, $3, $4, $5)",
    [req.params.id, player, seq, move, action]
  );
  await queue.add("apply-input", { room: req.params.id, player, seq });
  res.sendStatus(202);
});

module.exports = router;
