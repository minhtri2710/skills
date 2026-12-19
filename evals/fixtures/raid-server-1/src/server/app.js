const express = require("express");
const rooms = require("./routes/rooms");
const inputs = require("./routes/inputs");

const app = express();
app.use(express.json());
app.use("/rooms", rooms);
app.use("/rooms/:id/inputs", inputs);
app.listen(process.env.PORT || 8080);
