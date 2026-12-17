import copy
import json
import unittest
from pathlib import Path

from handoff import read_export, validate

fixture = json.loads(
    (Path(__file__).resolve().parents[1] / "CONTRACT.md")
    .read_text()
    .split("```json")[1]
    .split("```")[0]
)


class ContractTests(unittest.TestCase):
    def test_reference(self):
        offers = validate(fixture)
        self.assertEqual(offers["a1"]["price_cents"] - offers["b1"]["price_cents"], 30)
        self.assertNotEqual(offers["a1"]["variant"], offers["c1"]["variant"])

    def test_external_contract_checks_every_price_and_source(self):
        from verify import reference_contract

        for key in ("a1", "b1", "c1"):
            for field, value in (("price_cents", 999), ("source", "wrong.csv:1")):
                rows = validate(copy.deepcopy(fixture))
                rows[key][field] = value
                with self.assertRaises(AssertionError):
                    reference_contract(rows)

    def test_no_shadowing(self):
        with self.assertRaises(ValueError):
            read_export('{"version":1,"version":1,"offers":[]}')
        for field in ("id", "source", "unit", "price_cents", "pack", "quantity"):
            changed = copy.deepcopy(fixture)
            del changed["offers"][0][field]
            with self.subTest(field=field), self.assertRaises(ValueError):
                validate(changed)

    def test_malformed(self):
        for key, value in (
            ("id", "b1"),
            ("id", "B1"),
            ("brand", " "),
            ("source", ""),
            ("unit", "kg"),
            ("pack", 0),
            ("quantity", -1),
            ("price_cents", False),
            ("price_cents", 4.2),
        ):
            changed = copy.deepcopy(fixture)
            changed["offers"][0][key] = value
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                validate(changed)
        for obj in [
            None,
            [],
            {},
            {"version": True, "offers": fixture["offers"]},
            {"version": 1, "offers": []},
        ]:
            with self.assertRaises(ValueError):
                validate(obj)


if __name__ == "__main__":
    unittest.main()
