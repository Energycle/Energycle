#!/usr/bin/env python3
"""Search data/machines.csv by product name, throughput and drive power.

    python3 tools/find_machines.py shredder --throughput 800
    python3 tools/find_machines.py pelletiz --max-power 100
    python3 tools/find_machines.py --list
"""
import argparse
import csv
import math
import sys
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
SINGLE_FIGURE_FLOOR = 0.5


def load(name="machines.csv"):
    with open(DATA / name, encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def search(machines, words=(), throughput=None, max_power=None):
    """Return (matches, unknown).

    A machine matches a throughput that lies inside its published range. Where the page gives a
    single figure, the range is taken as half of that figure up to the figure itself. The power
    limit applies to the main drive plus the compactor, if there is one.

    "unknown" holds the machines that fit the words but lack a figure one of the filters needs.
    A range published for a whole series counts as lacking, as it says nothing about one model.
    """
    words = " ".join(words).lower().split()
    found, unknown = [], []
    for machine in machines:
        name = f"{machine['category']} {machine['product']} {machine['model']}".lower()
        if not all(word in name for word in words):
            continue
        lacking = False
        if throughput is not None:
            if machine["throughput_scope"] == "model":
                high = float(machine["throughput_max_kg_h"])
                low = float(machine["throughput_min_kg_h"] or high * SINGLE_FIGURE_FLOOR)
                if not low <= throughput <= high:
                    continue
            else:
                lacking = True
        if max_power is not None:
            if machine["main_drive_max_kw"]:
                power = float(machine["main_drive_max_kw"]) + float(machine["compactor_kw"] or 0)
                if power > max_power:
                    continue
            else:
                lacking = True
        (unknown if lacking else found).append(machine)
    return found, unknown


def span(low, high):
    if not high:
        return "-"
    return f"{low}-{high}" if low and low != high else high


def table(machines):
    rows = [("Product", "Model", "Throughput kg/h", "Drive kW", "Weight kg")]
    for m in machines:
        throughput = span(m["throughput_min_kg_h"], m["throughput_max_kg_h"])
        if m["throughput_scope"] == "series":
            throughput += " (series)"
        power = span(m["main_drive_min_kw"], m["main_drive_max_kw"])
        if m["compactor_kw"]:
            power += f" + {m['compactor_kw']} compactor"
        rows.append((m["product"], m["model"], throughput, power, m["weight_kg"] or "-"))
    widths = [max(len(row[i]) for row in rows) for i in range(len(rows[0]))]
    rows.insert(1, tuple("-" * width for width in widths))
    return "\n".join("  ".join(c.ljust(w) for c, w in zip(row, widths)).rstrip() for row in rows)


def count(machines):
    return f"{len(machines)} model{'' if len(machines) == 1 else 's'}"


def positive(text):
    try:
        number = float(text)
    except ValueError:
        number = math.nan
    if not (math.isfinite(number) and number > 0):
        raise argparse.ArgumentTypeError(f"{text!r} is not a positive number")
    return number


def main(argv=None):
    parser = argparse.ArgumentParser(description="Search the machine table.")
    parser.add_argument("words", nargs="*", metavar="WORD",
                        help="text to find in the category, product or model name")
    parser.add_argument("--throughput", type=positive, metavar="KG_H",
                        help="only models suited to this throughput")
    parser.add_argument("--max-power", type=positive, metavar="KW",
                        help="only models whose main drive and compactor together "
                             "need no more than this")
    parser.add_argument("--list", action="store_true", help="list the product names and stop")
    args = parser.parse_args(argv)

    machines = load()
    if args.list:
        print("\n".join(dict.fromkeys(f"{m['category']}: {m['product']}" for m in machines)))
        return 0
    found, unknown = search(machines, args.words, args.throughput, args.max_power)
    if found:
        print(table(found))
        print(f"\n{count(found)}")
    else:
        print("No model matches. Use --list to see the product names.", file=sys.stderr)
    if unknown:
        products = ", ".join(dict.fromkeys(m["product"] for m in unknown))
        print(f"Not checked, because a figure is missing: {count(unknown)} ({products})",
              file=sys.stdout if found else sys.stderr)
    lines = {row["line"] for row in load("washing_lines.csv")}
    words = " ".join(args.words).lower().split()
    if words and any(all(word in line.lower() for word in words) for line in lines):
        print("Complete washing lines are in data/washing_lines.csv.", file=sys.stderr)
    return 0 if found else 1


if __name__ == "__main__":
    sys.exit(main())
