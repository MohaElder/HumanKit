import test from "node:test";
import assert from "node:assert/strict";
import { phrase, sampleTrack } from "../playground/lipkit.js";

const lex = { phone: "F OW1 N", mum: "M AH1 M", see: "S IY1", through: "TH R UW1", knife: "N AY1 F" };
function peaks(word, dict = lex) {
  const plan = phrase(word, dict);
  const peak = [0, 0, 0, 0, 0, 0];
  for (let i = 0; i < plan.duration; i += 0.002) {
    plan.at(i).forEach((v, k) => {
      assert.ok(v >= 0 && v <= 1);
      peak[k] = Math.max(peak[k], v);
    });
  }
  return peak;
}
test("contact depends on pronunciation, including silent letters", () => {
  assert.ok(peaks("phone")[4] > 0.88);
  assert.equal(peaks("phone")[3], 0);
  assert.ok(peaks("mum")[3] > 0.99);
  assert.ok(peaks("through")[5] > 0.84);
  assert.ok(peaks("through")[1] > 0.86);
  assert.ok(peaks("see")[2] > 0.51);
  assert.ok(peaks("phone", {})[4] > 0.88);
  assert.ok(peaks("knife")[5] > 0.63);
});
test("rate, word-boundary realignment, punctuation and backward seeks", () => {
  const a = phrase("see, mum", lex);
  assert.ok(a.duration > phrase("see mum", lex).duration);
  assert.ok(a.duration > phrase("see, mum", lex, 1.3).duration);
  assert.equal(a.at(0.11)[3], 0);
  a.boundary(5, 0.11);
  assert.ok(a.at(0.12)[3] > 0.96);
  const first = a.at(0.12);
  assert.deepEqual(a.at(5), [0, 0, 0, 0, 0, 0]);
  a.at(0.26);
  a.boundary(0, 0.04);
  assert.deepEqual(a.at(0.12), first);
});
test("recorded tracks interpolate 50 Hz values and accept old three-channel exports", () => {
  const t = [
    [50, 0, 10],
    [0, 0, 0, 100, 0, 0],
  ];
  assert.deepEqual(sampleTrack(t, 0.01), [0.25, 0, 0.05, 0.5, 0, 0]);
  assert.deepEqual(sampleTrack(t, 0.02), [0, 0, 0, 1, 0, 0]);
  for (const x of [-1, 0.04, 1]) assert.deepEqual(sampleTrack(t, x), [0, 0, 0, 0, 0, 0]);
});
