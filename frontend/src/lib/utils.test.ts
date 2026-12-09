import assert from "node:assert/strict";
import test from "node:test";
import {
  formatBytes,
  formatCompactNumber,
  formatCurrency,
  formatDurationMs,
  formatNumber,
} from "./utils.ts";

test("formatting helpers produce consistent enterprise units", () => {
  assert.equal(formatNumber(1250000), "1,250,000");
  assert.equal(formatCompactNumber(2_450_000), "2.5M");
  assert.equal(formatCurrency(489000), "$489,000");
  assert.equal(formatBytes(0), "0 B");
  assert.equal(formatBytes(1024 * 1024), "1.0 MB");
  assert.equal(formatDurationMs(null), "—");
  assert.equal(formatDurationMs(450), "450 ms");
  assert.equal(formatDurationMs(42600), "42.6 s");
  assert.equal(formatDurationMs(120000), "2.0 m");
});
