const router = require("express").Router();
const db = require("../../db");

router.post("/", async (req, res) => {
  const { rows } = await db.query("INSERT INTO rooms (status) VALUES ('waiting') RETURNING id");
  res.status(201).json(rows[0]);
});

router.get("/:id/state", async (req, res) => {
  const { rows } = await db.query("SELECT state, tick FROM room_state WHERE room_id = $1", [req.params.id]);
  res.json(rows[0] || null);
});

router.patch("/:id", async (req, res) => {
  await db.query("UPDATE rooms SET status = $2 WHERE id = $1", [req.params.id, req.body.status]);
  res.sendStatus(204);
});

router.delete("/:id", async (req, res) => {
  await db.query("DELETE FROM rooms WHERE id = $1", [req.params.id]);
  res.sendStatus(204);
});

module.exports = router;
