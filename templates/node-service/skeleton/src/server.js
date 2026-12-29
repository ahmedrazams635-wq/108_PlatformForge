"use strict";
const http = require("node:http");

function handler(req, res) {
  const routes = {
    "/healthz": { status: "ok" },
    "/readyz": { status: "ready" },
    "/": { service: "${{ values.name }}", environment: process.env.APP_ENVIRONMENT || "local" },
  };
  const body = routes[req.url];
  res.writeHead(body ? 200 : 404, { "Content-Type": "application/json" });
  res.end(JSON.stringify(body || { error: "not found" }));
}

function createServer() {
  return http.createServer(handler);
}

if (require.main === module) {
  const port = Number(process.env.PORT || ${{ values.port }});
  const server = createServer().listen(port, () => console.log(`listening on ${port}`));
  process.on("SIGTERM", () => server.close());
}

module.exports = { createServer };
