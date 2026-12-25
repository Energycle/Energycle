"""Checks on the command-line tools.

reference_cases.json holds results produced by the code of the web calculator at
https://www.energycle.com/plastic-recycling-profit-calculator/
"""
import contextlib
import io
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import find_machines  # noqa: E402
import recycling_profit  # noqa: E402


def run(tool, *args):
    """Run a tool in this process and return (exit code, stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = tool.main(list(args))
        except SystemExit as stop:
            code = stop.code
    return code, out.getvalue(), err.getvalue()


class ProfitTest(unittest.TestCase):
    def test_same_results_as_the_web_calculator(self):
        defaults = recycling_profit.load_defaults()
        equipment = recycling_profit.load_equipment()
        cases = json.loads((ROOT / "tests" / "reference_cases.json").read_text())
        for case in cases:
            key = case["material"], case["product"]
            result = recycling_profit.calculate({**defaults[key], **case["inputs"]}, equipment[key])
            for name, expected in case["expected"].items():
                with self.subTest(key=key, inputs=case["inputs"], value=name):
                    if isinstance(expected, float):
                        self.assertAlmostEqual(result[name], expected, places=6)
                    else:
                        self.assertEqual(result[name], expected)

    def test_impossible_inputs_are_refused(self):
        for args in (["--impurity", "99"], ["--days", "40"], ["--shifts", "3", "--hours", "12"],
                     ["--product-price", "-1"], ["--energy", "nan"], ["--wage", "ten"]):
            with self.subTest(args=args):
                code, out, err = run(recycling_profit, "calc", "pet", "flakes", *args)
                self.assertEqual((code, out), (2, ""))
                self.assertIn("error:", err)

    def test_unknown_names_list_the_choices(self):
        self.assertIn("flakes, pellets", run(recycling_profit, "calc", "pet", "blocks")[2])
        self.assertIn("pet, hdpe, film, eps", run(recycling_profit, "calc", "abs", "flakes")[2])

    def test_loss_and_standstill_have_no_payback(self):
        for args in (["--product-price", "0"], ["--uptime", "0"], ["--throughput", "0"]):
            code, out, _ = run(recycling_profit, "calc", "film", "pellets", *args)
            self.assertEqual(code, 0)
            self.assertIn("the line does not make a profit", out)

    def test_no_budget_or_payback_above_the_largest_line(self):
        args = ("calc", "pet", "flakes", "--throughput", "1201")
        self.assertIn("needs a quote", run(recycling_profit, *args)[1])
        result = json.loads(run(recycling_profit, *args, "--json")[1])
        self.assertIsNone(result["budget_low_usd"])
        self.assertIsNone(result["payback_months_low"])

    def test_open_ended_budget_has_no_upper_payback(self):
        result = json.loads(run(recycling_profit, "calc", "eps", "pellets", "--json")[1])
        self.assertIsNotNone(result["payback_months_low"])
        self.assertIsNone(result["payback_months_high"])

    def test_json_output(self):
        result = json.loads(run(recycling_profit, "calc", "eps", "ingots",
                                "--throughput", "500", "--json")[1])
        self.assertEqual((result["equipment"], result["units"]), ("GL-HM400", 3))


class FindTest(unittest.TestCase):
    machines = find_machines.load()

    def models(self, *args, **kwargs):
        return [m["model"] for m in find_machines.search(self.machines, *args, **kwargs)[0]]

    def test_throughput_must_be_inside_the_range(self):
        self.assertIn("ERMSS-G800", self.models(["single-shaft"], throughput=800))
        self.assertNotIn("ERMSS-G800", self.models(["single-shaft"], throughput=801))
        self.assertNotIn("ERMSS-G800", self.models(["single-shaft"], throughput=599))

    def test_single_figure_matches_from_half_of_it(self):
        self.assertIn("RTM-57120", self.models(["metal"], throughput=600))
        self.assertNotIn("RTM-57120", self.models(["metal"], throughput=599))
        self.assertNotIn("RTM-57120", self.models(["metal"], throughput=1201))

    def test_power_limit_uses_the_upper_figure_plus_the_compactor(self):
        self.assertIn("EMP2-120", self.models(["pp/pe film pelletizer"], max_power=165))
        self.assertNotIn("EMP2-120", self.models(["pp/pe film pelletizer"], max_power=164))

    def test_series_ranges_are_reported_as_unknown(self):
        found, unknown = find_machines.search(self.machines, ["textile shredder"], throughput=500)
        self.assertEqual((len(found), len(unknown)), (0, 5))

    def test_missing_figures_are_mentioned(self):
        out = run(find_machines, "pelletizing", "--max-power", "100")[1]
        self.assertIn("a figure is missing: 5 models (BOPP film pelletizing line)", out)

    def test_washing_lines_are_pointed_out(self):
        self.assertIn("data/washing_lines.csv", run(find_machines, "bottle", "washing")[2])

    def test_no_match(self):
        code, out, err = run(find_machines, "toaster")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("--list", err)


class ReadmeTest(unittest.TestCase):
    def test_example_output_is_current(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        pattern = r"```console\n\$ python3 tools/(\w+)\.py ([^\n]*)\n(.*?)```"
        examples = re.findall(pattern, readme, re.S)
        self.assertEqual(len(examples), 2)
        for tool, args, shown in examples:
            actual = run({"find_machines": find_machines,
                          "recycling_profit": recycling_profit}[tool], *args.split())[1]
            self.assertEqual(shown, actual)


if __name__ == "__main__":
    unittest.main()
