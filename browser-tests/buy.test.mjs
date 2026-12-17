import test from "node:test";
import assert from "node:assert/strict";
import { compare, invoice, load } from "../docs/engine.mjs";
import sample from "../docs/sample.mjs";
const [a, b, c, d] = load(sample).rows;
test("Price and invoice deltas remain in cents", () => {
  assert.equal(compare(a, b).difference, -30);
  assert.equal(compare(b, a).difference, 30);
  assert.equal(invoice(b, "12", "54,00"), 360);
  assert.equal(invoice({ ...b, price: 480 }, "12", "54"), -360);
  assert.throws(() => invoice(b, "1.2", "4"));
});
test("The model cannot override eligibility checks", () => {
  assert.equal(compare(a, c).reason, "Autre variante");
  assert.equal(compare(a, d).reason, "Autre format");
  for (const patch of [
    { brand: "Other" },
    { unit: "g" },
    { name: "Cola sans caféine" },
    { name: "Eau minérale" },
    { name: "Cola avec sucre" },
  ])
    assert.equal(compare(a, { ...b, ...patch }).difference, undefined);
  assert.equal(
    compare(
      { ...a, name: "Biscuits avec gluten" },
      { ...b, name: "Biscuits sans gluten" },
    ).difference,
    undefined,
  );
});
test("An exact label and identical pack can be compared without trusting the classifier", () => {
  const ref = {
    ...a,
    name: "Café fin",
    brand: "Nova",
    variant: "fin",
    pack: 1,
    quantity: 250,
    unit: "g",
    price: 950,
  };
  const other = { ...ref, id: "q", price: 850 };
  assert.equal(compare(ref, other).difference, -100);
  assert.equal(compare(ref, { ...other, pack: 2 }).difference, undefined);
  assert.equal(
    compare({ ...a, name: "Café 20 %" }, { ...b, name: "Café 80 %" })
      .difference,
    undefined,
  );
});
