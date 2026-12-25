#!/usr/bin/env python3
"""Estimate output, monthly profit and equipment payback for a plastic recycling line.

    python3 tools/recycling_profit.py list
    python3 tools/recycling_profit.py calc hdpe pellets
    python3 tools/recycling_profit.py calc pet flakes --throughput 1000 --electricity 0.14

Money is in US dollars, mass in metric tonnes. Defaults come from data/calculator_defaults.csv
and equipment budgets from data/calculator_equipment.csv.
"""
import argparse
import csv
import json
import math
import sys
import textwrap
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"

# Installation, commissioning, wiring and piping as a share of the machine price.
INSTALL_LOW, INSTALL_HIGH = 0.10, 0.20

CAVEATS = [
    "This is an estimate at full output from the first day. For a complete new plant, plan on"
    " 18-36 months to allow for ramp-up and market swings.",
    "Gross profit is before depreciation, rent, freight and tax. Payback covers the machines plus"
    " 10-20% for installation. It leaves out freight, duty, building, permits and working capital.",
]

# name: (option, unit, lowest, highest, meaning)
INPUTS = {
    "throughput_kg_h": ("--throughput", "kg/h", 0, 100_000, "feedstock per running hour"),
    "shifts": ("--shifts", "per day", 0, 3, "shifts"),
    "hours_per_shift": ("--hours", "h", 0, 24, "hours per shift"),
    "days_per_month": ("--days", "per month", 0, 31, "working days"),
    "uptime_pct": ("--uptime", "%", 0, 100, "share of shift time the line runs"),
    "impurity_pct": ("--impurity", "%", 0, 95,
                     "dirt, moisture and other non-plastic in the feedstock"),
    "process_loss_pct": ("--loss", "%", 0, 95, "plastic lost in the process"),
    "feed_price_usd_t": ("--feed-price", "US$/t", -100_000, 100_000,
                         "feedstock price; negative if you are paid to take it"),
    "product_price_usd_t": ("--product-price", "US$/t", 0, 100_000, "selling price"),
    "electricity_usd_kwh": ("--electricity", "US$/kWh", 0, 100, "electricity price"),
    "wage_usd_month": ("--wage", "US$/month", 0, 1_000_000, "cost per worker"),
    "workers_per_shift": ("--workers", "per shift", 0, 1_000, "workers"),
    "energy_kwh_t": ("--energy", "kWh/t", 0, 100_000, "electricity use per tonne of feedstock"),
    "other_cost_usd_t": ("--other-cost", "US$/t", 0, 100_000,
                         "water, chemicals, wear parts and maintenance per tonne of feedstock"),
}


def read_csv(name):
    with (DATA / name).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def load_defaults():
    """Return {(material, product): {input name: value}} in file order."""
    return {
        (row["material"], row["product"]): {name: float(row[name]) for name in INPUTS}
        for row in read_csv("calculator_defaults.csv")
    }


def load_equipment():
    """Return {(material, product): [size, ...]} with sizes in ascending order."""
    equipment = {}
    for row in read_csv("calculator_equipment.csv"):
        for name in ("max_throughput_kg_h", "budget_low_usd", "budget_high_usd"):
            row[name] = float(row[name])
        equipment.setdefault((row["material"], row["product"]), []).append(row)
    return equipment


def choose_equipment(sizes, throughput):
    """Pick the smallest size that covers the throughput and return it with its budget.

    Above the largest size there is no budget, unless the machine can be used in multiples.
    An open-ended budget has a low end only.
    """
    size = next((s for s in sizes if throughput <= s["max_throughput_kg_h"]), None)
    units, note = 1, None
    if size is None:
        size = sizes[-1]
        limit = f"{size['max_throughput_kg_h']:,.0f} kg/h"
        if size["above_max"] == "custom_quote":
            return {
                "equipment": None, "units": None, "budget_low_usd": None, "budget_high_usd": None,
                "budget_open_ended": True,
                "note": f"Above {limit} the line needs a quote, so there is no budget or payback."
                        " The number of workers is not adjusted to the larger line either.",
            }
        units = math.ceil(throughput / size["max_throughput_kg_h"])
        note = f"One unit handles up to {limit}, so this uses {units} units."
    return {
        "equipment": size["equipment"],
        "units": units,
        "budget_low_usd": size["budget_low_usd"] * units,
        "budget_high_usd": size["budget_high_usd"] * units,
        "budget_open_ended": size["budget_open_ended"] == "yes",
        "note": note,
    }


def payback_months(profit, choice):
    """Return (low, high). Both are None without a profit or a budget."""
    if profit <= 0 or choice["budget_low_usd"] is None:
        return None, None
    low = choice["budget_low_usd"] * (1 + INSTALL_LOW) / profit
    if choice["budget_open_ended"]:
        return low, None
    return low, choice["budget_high_usd"] * (1 + INSTALL_HIGH) / profit


def check_inputs(inputs):
    for name, (option, unit, low, high, _) in INPUTS.items():
        value = inputs[name]
        if not (math.isfinite(value) and low <= value <= high):
            raise ValueError(f"{option} must be between {low:,} and {high:,} {unit}, not {value:g}")
    if inputs["shifts"] * inputs["hours_per_shift"] > 24:
        raise ValueError("--shifts times --hours is more than 24 hours a day")


def calculate(inputs, sizes):
    """Return the unrounded result for one line. Raises ValueError for impossible inputs."""
    check_inputs(inputs)
    i = inputs
    yield_share = (1 - i["impurity_pct"] / 100) * (1 - i["process_loss_pct"] / 100)
    hours = i["shifts"] * i["hours_per_shift"] * i["days_per_month"] * i["uptime_pct"] / 100
    feed = i["throughput_kg_h"] * hours / 1000
    output = feed * yield_share

    revenue = output * i["product_price_usd_t"]
    costs = {
        "feedstock": feed * i["feed_price_usd_t"],
        "electricity": feed * i["energy_kwh_t"] * i["electricity_usd_kwh"],
        "labor": i["workers_per_shift"] * i["shifts"] * i["wage_usd_month"],
        "other": feed * i["other_cost_usd_t"],
    }
    cost = sum(costs.values())
    profit = revenue - cost

    choice = choose_equipment(sizes, i["throughput_kg_h"])
    low, high = payback_months(profit, choice)
    low_drop, high_drop = payback_months(profit - 0.10 * revenue, choice)
    return {
        "inputs": dict(inputs),
        "yield_pct": yield_share * 100,
        "running_hours_per_month": hours,
        "feedstock_t_month": feed,
        "output_t_month": output,
        "output_t_year": output * 12,
        "revenue_usd_month": revenue,
        "cost_usd_month": cost,
        "cost_breakdown_usd_month": costs,
        "gross_profit_usd_month": profit,
        "gross_margin_pct": profit / revenue * 100 if revenue else None,
        "break_even_price_usd_t": cost / output if output else None,
        **choice,
        "payback_months_low": low,
        "payback_months_high": high,
        "payback_months_low_if_selling_price_drops_10pct": low_drop,
        "payback_months_high_if_selling_price_drops_10pct": high_drop,
        "caveats": CAVEATS,
    }


def usd(value):
    return f"{'-' if round(value) < 0 else ''}US${abs(value):,.0f}"


def months(low, high):
    if low is None:
        return "none, the line does not make a profit"
    return f"{low:,.1f} months or more" if high is None else f"{low:,.1f} to {high:,.1f} months"


def report(material, product, result, changed):
    r = result
    lines = [f"{material} -> {product}", "", "Inputs (* = set by you)"]
    for name, (option, unit, _, _, _) in INPUTS.items():
        mark = "*" if name in changed else " "
        lines.append(f"{mark} {option[2:]:<20}{r['inputs'][name]:>10,g} {unit}")

    def section(title, rows):
        lines.extend(["", title] + [f"  {label:<20}{value:>14}" for label, value in rows])

    section("Per month", [
        ("Feedstock", f"{r['feedstock_t_month']:,.1f} t"),
        ("Product", f"{r['output_t_month']:,.1f} t"),
        ("Revenue", usd(r["revenue_usd_month"])),
        *((f"  {name}", usd(-value)) for name, value in r["cost_breakdown_usd_month"].items()),
        ("Gross profit", usd(r["gross_profit_usd_month"])),
    ])
    margin, price = r["gross_margin_pct"], r["break_even_price_usd_t"]
    section("Per tonne of product", [
        ("Yield", f"{r['yield_pct']:.1f} %"),
        ("Break-even price", "-" if price is None else usd(price)),
        ("Gross margin", "-" if margin is None else f"{margin:.1f} %"),
    ])
    if r["equipment"]:
        units = f"{r['units']} x " if r["units"] > 1 else ""
        plus = " or more" if r["budget_open_ended"] else ""
        budget = f"{usd(r['budget_low_usd'])} to {usd(r['budget_high_usd'])}{plus}"
        drop = "_if_selling_price_drops_10pct"
        lines += [
            "", "Equipment",
            f"  Suggested           {units}{r['equipment']}",
            f"  Budget, FOB China   {budget}",
            "",
            "Payback at full output",
            f"  At these prices     {months(r['payback_months_low'], r['payback_months_high'])}",
            "  Selling price -10%  "
            + months(r["payback_months_low" + drop], r["payback_months_high" + drop]),
        ]
    for text in filter(None, [r["note"], *r["caveats"]]):
        lines += ["", textwrap.fill(text, 88)]
    return "\n".join(lines)


def default_table(defaults):
    columns = [("throughput_kg_h", "kg/h"), ("impurity_pct", "impurity %"),
               ("process_loss_pct", "loss %"), ("energy_kwh_t", "kWh/t"),
               ("workers_per_shift", "workers"), ("feed_price_usd_t", "feed US$/t"),
               ("product_price_usd_t", "product US$/t")]
    lines = [f"{'material':<10}{'product':<9}" + "".join(f"{title:>15}" for _, title in columns)]
    for (material, product), values in defaults.items():
        cells = "".join(f"{values[name]:>15g}" for name, _ in columns)
        lines.append(f"{material:<10}{product:<9}{cells}")
    return "\n".join(lines)


def number(text):
    try:
        return float(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not a number") from None


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Estimate output, monthly profit and payback for a plastic recycling line.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="show materials, products and their main defaults")
    calc = commands.add_parser("calc", help="calculate one line",
                               description="Inputs you leave out use the defaults for the product.")
    calc.add_argument("material", help="pet, hdpe (also rigid PP), film (PE and PP) or eps")
    calc.add_argument("product", help="flakes, pellets, regrind, blocks or ingots; see 'list'")
    for name, (option, unit, _, _, meaning) in INPUTS.items():
        calc.add_argument(option, dest=name, type=number, metavar="N", help=f"{meaning} ({unit})"
                          .replace("%", "%%"))
    calc.add_argument("--json", action="store_true", help="print unrounded results as JSON")
    args = parser.parse_args(argv)

    defaults = load_defaults()
    if args.command == "list":
        print(default_table(defaults))
        return 0

    key = args.material.lower(), args.product.lower()
    if key not in defaults:
        products = [product for material, product in defaults if material == key[0]]
        if products:
            choices = ", ".join(products)
            calc.error(f"{key[0]} has no product {args.product!r}; choose from {choices}")
        materials = ", ".join(dict.fromkeys(material for material, _ in defaults))
        calc.error(f"unknown material {args.material!r}; choose from {materials}")

    changed = {name: getattr(args, name) for name in INPUTS if getattr(args, name) is not None}
    try:
        result = calculate({**defaults[key], **changed}, load_equipment()[key])
    except ValueError as error:
        calc.error(str(error))
    if args.json:
        print(json.dumps({"material": key[0], "product": key[1], **result}, indent=2))
    else:
        print(report(*key, result, changed))
    return 0


if __name__ == "__main__":
    sys.exit(main())
