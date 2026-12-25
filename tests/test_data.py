"""Checks on the CSV files, driven by the schemas in datapackage.json."""
import csv
import datetime
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_machines as build  # noqa: E402

PACKAGE = json.loads((ROOT / "datapackage.json").read_text(encoding="utf-8"))
RESOURCES = {resource["name"]: resource for resource in PACKAGE["resources"]}


def rows(name):
    with (ROOT / RESOURCES[name]["path"]).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


class SchemaTest(unittest.TestCase):
    def test_every_csv_is_described(self):
        described = {resource["path"] for resource in RESOURCES.values()}
        present = {f"data/{path.name}" for path in (ROOT / "data").glob("*.csv")}
        self.assertEqual(described, present)

    def test_files_match_their_schemas(self):
        for name, resource in RESOURCES.items():
            schema = resource["schema"]
            table = rows(name)
            self.assertTrue(table, name)
            self.assertEqual([field["name"] for field in schema["fields"]], list(table[0]), name)
            keys = [tuple(row[column] for column in schema["primaryKey"]) for row in table]
            self.assertEqual(len(keys), len(set(keys)), f"duplicate keys in {name}")
            for line, row in enumerate(table, start=2):
                for field in schema["fields"]:
                    with self.subTest(file=name, line=line, column=field["name"]):
                        self.check(field, row[field["name"]])

    def check(self, field, value):
        rules = field.get("constraints", {})
        self.assertEqual(value, value.strip())
        if not value:
            self.assertFalse(rules.get("required"), "empty required cell")
            return
        if field["type"] == "number":
            self.assertGreaterEqual(float(value), rules.get("minimum", float("-inf")))
        elif field["type"] == "date":
            datetime.date.fromisoformat(value)
        if "enum" in rules:
            self.assertIn(value, rules["enum"])


class ConsistencyTest(unittest.TestCase):
    def test_ranges_are_in_order(self):
        for name, resource in RESOURCES.items():
            columns = [field["name"] for field in resource["schema"]["fields"]]
            pairs = [(c, c.replace("_min_", "_max_")) for c in columns if "_min_" in c]
            for row in rows(name):
                for low, high in pairs:
                    if row[low]:
                        self.assertLessEqual(float(row[low]), float(row[high]), (low, row))

    def test_products_and_sources_match(self):
        products = {row["product"] for row in rows("machines")}
        self.assertEqual(products, {row["product"] for row in rows("machine_specs_as_published")})
        lines = {row["line"] for row in rows("washing_lines")}
        self.assertEqual(products | lines, {row["product"] for row in rows("sources")})

    def test_machines_csv_is_up_to_date(self):
        command = [sys.executable, str(ROOT / "scripts" / "build_machines.py"), "--check"]
        done = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)


class ParsingTest(unittest.TestCase):
    """Every notation used on the product pages, with results worked out by hand."""

    def test_throughput(self):
        for parameter, value, low, high in (
            ("Capacity", "400–800 kg/h", "400", "800"),
            ("Capacity (kg/h)", "~300", None, "300"),
            ("Capacity (t/h)", "0.5 – 1.0", "500", "1000"),
            ("Throughput", "0.5 – 1 ton/h", "500", "1000"),
            ("Throughput for OCC", "3 – 7 tons/hr", "3000", "7000"),
            ("Conveying Capacity", "500 kg/h – 5 t/h (Customized)", "500", "5000"),
        ):
            with self.subTest(value=value):
                result = build.parse_throughput(parameter, value)
                self.assertEqual(result.pop("throughput_min_kg_h", None), low)
                self.assertEqual(result, {"throughput_max_kg_h": high})
        self.assertEqual(build.parse_throughput("Capacity (m³/h)", "30"), {"flow_m3_h": "30"})
        self.assertEqual(build.parse_throughput("Capacity", "20-40 pcs/h"), {})

    def test_power(self):
        for value, expected in (
            ("37 kW", (37, 37)), ("20", (20, 20)), ("Approx. 45 kW", (45, 45)),
            ("45 – 55 kW", (45, 55)), ("18.5 / 22 kW", (18.5, 22)), ("Up to 160", (None, 160)),
            ("30 + 37 kW", (67, 67)), ("22 x 2 kW", (44, 44)), ("2 x 30 kW", (60, 60)),
            ("Dual 7.5 kW Geared Motors with VFD", (15, 15)), ("3 HP (2.2)", (2.2, 2.2)),
            ("36 kW (Electric)", (36, 36)),
        ):
            with self.subTest(value=value):
                self.assertEqual(build.parse_power(value), expected)
        for value in ("on request", "3 motors, 5 kW", ""):
            with self.subTest(value=value), self.assertRaises(ValueError):
                build.parse_power(value)

    def test_weight_and_size(self):
        self.assertEqual(build.parse_weight("Approx. 13 tons"), "13000")
        self.assertEqual(build.parse_weight("1,600"), "1600")
        size = {"length_mm": "1410", "width_mm": "1085", "height_mm": "1600"}
        self.assertEqual(build.parse_dimensions("1,410×1,085×1,600 mm"), size)
        size = {"length_mm": "22000", "width_mm": "12000", "height_mm": "6000"}
        self.assertEqual(build.parse_dimensions("22×12×6 m"), size)


class KnownRowsTest(unittest.TestCase):
    """Rows copied by hand from the product pages, to catch slips in the data itself."""

    def test_machines(self):
        table = {(row["product"], row["model"]): row for row in rows("machines")}
        columns = ("throughput_min_kg_h", "throughput_max_kg_h", "main_drive_min_kw",
                   "main_drive_max_kw", "compactor_kw", "weight_kg", "length_mm", "width_mm",
                   "height_mm")
        for key, expected in {
            ("Double-shaft shredder", "ERMDS1400"): "2000 3000 110 110 - 11800 - - -",
            ("HDPE pipe shredder", "RTM-W600"): "- 800 67 67 - - 12500 2500 1800",
            ("Semi-automatic horizontal baler", "RTM300WB7070"):
                "500 1000 11 11 - 4000 4200 1100 1900",
            ("PP/PE film pelletizer", "EMP2-180"): "800 1000 280 315 180 - - - -",
            ("EPS hot-melt densifier", "GL-HM100"): "40 50 5.5 5.5 - 1000 1410 1085 1600",
            ("Eddy current separator", "ERM-ECS 400"): "- - - - - 895 4600 1223 1200",
        }.items():
            with self.subTest(key=key):
                self.assertEqual([table[key][c] or "-" for c in columns], expected.split())

    def test_washing_lines(self):
        table = {(row["line"], row["capacity_kg_h"]): row for row in rows("washing_lines")}
        for key, expected in {
            ("HDPE bottle washing line", "500"): ("220", "400", "8", "1", "350"),
            ("Rigid PP/HDPE/PVC washing line", "2000"): ("368", "1000", "4", "5", ""),
            ("PP woven bag and raffia washing line", "1000"): ("430", "500", "6", "5", ""),
        }.items():
            row = table[key]
            actual = tuple(row[c] for c in ("installed_power_kw", "floor_area_m2", "staff",
                                            "water_m3_h", "steam_kg_h"))
            self.assertEqual(actual, expected, key)


class ReadmeCountsTest(unittest.TestCase):
    readme = (ROOT / "README.md").read_text(encoding="utf-8")

    def test_row_counts(self):
        shown = dict(re.findall(r"\]\(data/(\w+)\.csv\) \| ([\d,]+) \|", self.readme))
        self.assertEqual(shown, {name: f"{len(rows(name)):,}" for name in RESOURCES})

    def test_models_by_category(self):
        shown = dict(re.findall(r"^\| ([A-Z][^|\[]+) \| (\d+) \|", self.readme, re.M))
        actual = {}
        for row in rows("machines"):
            actual[row["category"]] = actual.get(row["category"], 0) + 1
        self.assertEqual({name: int(count) for name, count in shown.items()}, actual)

    def test_coverage(self):
        numbers = re.search(r"known for (\d+) models and main drive power for (\d+)", self.readme)
        machines = rows("machines")
        columns = "throughput_max_kg_h", "main_drive_max_kw"
        self.assertEqual([int(n) for n in numbers.groups()],
                         [sum(bool(m[column]) for m in machines) for column in columns])


if __name__ == "__main__":
    unittest.main()
