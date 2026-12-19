const Queue = require("bull");
module.exports = new Queue("game", process.env.REDIS_URL || "redis://127.0.0.1:6379");
