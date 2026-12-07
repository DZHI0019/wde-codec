const fs = require("node:fs");
const api = require("../src/wde/player/decoder.js");
(async () => {
  const result = await api.decodeRaw(fs.readFileSync(process.argv[2]), {
    yieldEvery: 0,
  });
  const out = Buffer.alloc(result.info.samples * result.info.channels * 8);
  let offset = 0;
  for (const channel of result.channels)
    for (const value of channel) {
      out.writeDoubleLE(value, offset);
      offset += 8;
    }
  fs.writeFileSync(process.argv[3], out);
})().catch((e) => {
  console.error(e.message);
  process.exitCode = 2;
});
