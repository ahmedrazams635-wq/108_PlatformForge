"use strict";
const test = require("node:test");
const assert = require("node:assert");
const { createServer } = require("../src/server");

test("health endpoint", async () => {
  const server = createServer().listen(0);
  try {
    const res = await fetch(`http://127.0.0.1:${server.address().port}/healthz`);
    assert.deepStrictEqual(await res.json(), { status: "ok" });
  } finally {
    server.close();
  }
});
