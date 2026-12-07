const fs = require("node:fs"),
  api = require("../src/wde/player/decoder.js");
(async () => {
  const result = await api.decodeRaw(fs.readFileSync(process.argv[2]), {
    yieldEvery: 0,
  });
  const vals = result.channels.map((ch) => Array.from(ch));
  process.stdout.write(JSON.stringify({ info: result.info, channels: vals }));
})().catch((e) => {
  console.error(e.message);
  process.exitCode = 2;
});
