import test from "node:test";
import assert from "node:assert/strict";
import { retry } from "../index.js";

test("retry increments", () => {
  assert.equal(retry(0), 1);
});
