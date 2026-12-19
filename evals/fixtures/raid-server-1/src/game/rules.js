// Advances a room by one input or one tick. Enemies move toward the nearest player.
function step(state, input) {
  const next = JSON.parse(JSON.stringify(state));
  if (input) {
    const p = next.players[input.player_id];
    if (input.move) { p.x += input.move.dx; p.y += input.move.dy; }
    if (input.action === "attack") next.events.push({ type: "attack", by: input.player_id });
  } else {
    for (const e of next.enemies) {
      const t = next.players[0];
      e.x += Math.sign(t.x - e.x); e.y += Math.sign(t.y - e.y);
    }
  }
  return next;
}
module.exports = { step };
