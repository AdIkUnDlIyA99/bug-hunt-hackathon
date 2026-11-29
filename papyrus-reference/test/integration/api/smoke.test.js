"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const { startApp, registerUser, cookieMaxAge } = require("../../helpers/http");

// Smoke pass: the same API questions on a cold start and on a warm start
// (same process, already-seeded database) must get the same answers.
test("cold and warm starts answer identically", async () => {
  const app = await startApp();
  try {
    const coldHealth = await app.call("GET", "/api/health");
    assert.equal(coldHealth.status, 200);
    assert.equal(coldHealth.body.db, "ok");

    const coldNotes = await app.call("GET", "/api/notes");
    assert.equal(coldNotes.status, 200);
    assert.equal(coldNotes.body.notes.length, 12);

    const { cookie, email, user } = await registerUser(app);
    const mine = await app.call("GET", "/api/notes/mine", { cookie });
    assert.equal(mine.status, 200);
    assert.equal(mine.body.notes.length, 0);
    assert.ok(user.id > 3, "seeded users come first");

    // Warm start: the same app process, data already on disk in memory.
    // uptime_s has a one-second granularity and may cross a boundary, so
    // compare only the stable health fields and check uptime_s separately.
    const warmHealth = await app.call("GET", "/api/health");
    assert.equal(warmHealth.status, 200);
    for (const field of ["ok", "version", "db"]) {
      assert.equal(warmHealth.body[field], coldHealth.body[field], `${field} is stable across a warm start`);
    }
    for (const body of [coldHealth.body, warmHealth.body]) {
      assert.ok(
        Number.isInteger(body.uptime_s) && body.uptime_s >= 0,
        "uptime_s is a non-negative integer"
      );
    }
    const warmNotes = await app.call("GET", "/api/notes");
    assert.equal(warmNotes.body.notes.length, 12);
    const warmLogin = await app.call("POST", "/api/auth/login", {
      body: { email, password: "correct-horse-1" },
    });
    assert.equal(warmLogin.status, 200);
    assert.ok(cookieMaxAge(warmLogin.setCookie) >= 604800);
  } finally {
    await app.close();
  }
});
