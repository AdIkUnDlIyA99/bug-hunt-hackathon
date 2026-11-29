"use strict";

const path = require("node:path");
const crypto = require("node:crypto");
const express = require("express");
const CONFIG = require("./config/default");
const env = require("./config/env");
const { openDb, closeDb } = require("./db/client");
const { seedIfEmpty } = require("./db/seeds/campus");
const { sessionMiddleware } = require("./http/middleware/session");
const { errorHandler } = require("./http/middleware/error-handler");
const authRouter = require("./http/routes/auth");
const notesRouter = require("./http/routes/notes");
const searchRouter = require("./http/routes/search");
const commentsRouter = require("./http/routes/comments");
const tagsRouter = require("./http/routes/tags");
const bookmarksRouter = require("./http/routes/bookmarks");
const profileRouter = require("./http/routes/profile");
const adminRouter = require("./http/routes/admin");
const healthRouter = require("./http/routes/health");
const { startWorker } = require("./workers/digest");

function createApp() {
  const db = openDb();
  seedIfEmpty(db);
  const app = express();
  app.disable("x-powered-by");
  // Every request, including ones rejected before routing, carries an id so
  // the error envelope can echo it back to the caller.
  app.use((req, _res, next) => {
    req.id = crypto.randomUUID();
    next();
  });
  app.use(express.json({ limit: CONFIG.jsonBodyLimitBytes }));
  app.use(express.static(path.join(__dirname, "public")));
  app.use(sessionMiddleware);
  app.use("/api/auth", authRouter);
  app.use("/api/notes", notesRouter);
  app.use("/api/search", searchRouter);
  app.use("/api/comments", commentsRouter);
  app.use("/api/tags", tagsRouter);
  app.use("/api/bookmarks", bookmarksRouter);
  app.use("/api/profile", profileRouter);
  app.use("/api/admin", adminRouter);
  app.use("/api/health", healthRouter);
  app.get("/admin", (req, res) => {
    res.sendFile(path.join(__dirname, "public", "admin.html"));
  });
  app.use((req, res) => {
    res.status(404).json({ error: "not_found", detail: "No such route." });
  });
  app.use(errorHandler);
  return app;
}

if (require.main === module) {
  const server = createApp().listen(env.port, env.host, () => {
    console.log(`Papyrus listening on http://${env.host}:${env.port}`);
  });
  server.on("error", (err) => {
    console.error("[papyrus:server]", err.message);
    closeDb();
    process.exitCode = 1;
  });
  const worker = startWorker(env.digestIntervalSeconds);
  process.on("SIGTERM", () => {
    server.close(() => {
      clearInterval(worker);
      closeDb();
      process.exit(0);
    });
  });
}

module.exports = { createApp };
