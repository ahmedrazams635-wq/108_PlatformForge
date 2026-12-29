import test from "node:test";
import assert from "node:assert";
import { greeting } from "../src/greeting.mjs";

test("greeting follows the time of day", () => {
  assert.strictEqual(greeting(9), "Good morning");
  assert.strictEqual(greeting(13), "Good afternoon");
  assert.strictEqual(greeting(22), "Good evening");
});
