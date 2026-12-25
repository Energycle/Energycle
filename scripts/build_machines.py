#!/usr/bin/env python3
"""Build data/machines.csv (numeric, one row per model) from data/machine_specs_as_published.csv.

The published tables use different names and units for the same quantity, for example
"Motor Power: 22 x 2 kW", "Main Motor Power (kW): 37" or "Compressor Power: 3 HP (2.2)".
This script maps them to one set of numeric columns. It stops with an error on any value it
cannot read, so a new notation has to be handled on purpose.

    python3 scripts/build_machines.py            write data/machines.csv
    python3 scripts/build_machines.py --check    only check that the file is up to date
"""
import csv
import io
import re
import sys
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"

COLUMNS = [
    "category", "product", "model",
    "throughput_min_kg_h", "throughput_max_kg_h", "throughput_scope", "flow_m3_h",
    "main_drive_min_kw", "main_drive_max_kw", "compactor_kw", "heating_kw",
    "total_power_min_kw", "total_power_max_kw", "weight_kg", "length_mm", "width_mm", "height_mm",
]

THROUGHPUT = {
    "Approx. Capacity", "Approx. Output", "Capacity", "Capacity (kg/h)", "Capacity (m³/h)",
    "Capacity (t/h)", "Conveying Capacity", "Max Capacity", "Output", "Output (kg/h)",
    "Output Capacity", "Reference Capacity", "Reference Throughput", "Throughput",
    "Throughput for OCC", "Typical Output (kg/h)",
}
MAIN_DRIVE = {
    "Compressor Power [HP (kW)]", "Drive Motor Configuration", "Driving Motor",
    "Extruder Power", "Main Extruder Power", "Main Motor", "Main Motor Power",
    "Main Motor Power (kW)", "Main Power", "Motor Power", "Motor Power (kW)", "Power",
    "Scraper Power (kW)",
}
SINGLE_POWER = {"Compactor Power": "compactor_kw", "Heating Power": "heating_kw"}
TOTAL_POWER = {"Power (Line)", "Total Input Power [kW]", "Total Power", "Total Power (kW)"}
WEIGHT = {"Machine Weight", "Operating Weight [kg]", "Weight", "Weight (kg)"}
DIMENSIONS = {
    "Dimensions", "Dimensions (L × W × H)", "Dimensions (L×W×H)",
    "Dimensions L × W × H (mm)", "Dimensions L×W×H (mm)", "Footprint",
    "Overall Dimension", "Overall Dimensions",
}

# These pages give one throughput range for the whole series, not one per model.
SERIES_RANGE = {"Screw conveyor", "Textile shredder"}

NUM = r"(\d+(?:\.\d+)?)"


def plain(text):
    """Remove thousands separators: '1,600' -> '1600'."""
    return re.sub(r"(?<=\d),(?=\d{3})", "", text)


def fmt(number):
    return f"{number:.10g}"


def parse_throughput(parameter, value):
    value = plain(value)
    context = f"{value} {parameter}"
    if "pcs/h" in value:  # tires per hour, not a mass flow
        return {}
    if "m³/h" in context:
        return {"flow_m3_h": fmt(float(re.search(NUM, value)[1]))}
    mixed = re.match(rf"{NUM} kg/h – {NUM} t/h", value)
    if mixed:
        low, high = float(mixed[1]), float(mixed[2]) * 1000
        return {"throughput_min_kg_h": fmt(low), "throughput_max_kg_h": fmt(high)}
    factor = 1000 if re.search(r"t/h|tons?/h", context) else 1
    numbers = [float(n) * factor for n in re.findall(NUM, re.split(r"kg/h|ton", value)[0])]
    if len(numbers) not in (1, 2):
        raise ValueError(f"cannot read throughput {parameter}: {value}")
    result = {"throughput_max_kg_h": fmt(numbers[-1])}
    if len(numbers) == 2:
        result["throughput_min_kg_h"] = fmt(numbers[0])
    return result


def parse_power(value):
    """Return (min, max) in kW. Two main motors are added together.

    A slash between two sizes, as in "18.5 / 22 kW", is read as a choice of motor and gives
    the range 18.5 to 22.
    """
    value = plain(value)
    match = re.fullmatch(rf"{NUM} HP \({NUM}\)", value)
    if match:
        return float(match[2]), float(match[2])
    match = re.fullmatch(rf"(?:Dual|2 x) {NUM} kW.*|{NUM} (?:kW )?x 2(?: kW)?|{NUM}×2", value)
    if match:
        each = float(next(group for group in match.groups() if group))
        return 2 * each, 2 * each
    match = re.fullmatch(rf"{NUM} \+ {NUM} kW", value)
    if match:
        total = float(match[1]) + float(match[2])
        return total, total
    match = re.fullmatch(rf"Up to {NUM}", value)
    if match:
        return None, float(match[1])
    match = re.fullmatch(rf"(?:Approx\. )?{NUM}(?: kW)?(?: \(.*\))?", value)
    if match:
        return float(match[1]), float(match[1])
    match = re.fullmatch(rf"{NUM} ?[–/-] ?{NUM}(?: kW)?(?: \(.*\))?", value)
    if match:
        return float(match[1]), float(match[2])
    raise ValueError(f"cannot read power: {value}")


def parse_weight(value):
    value = plain(value)
    return fmt(float(re.search(NUM, value)[1]) * (1000 if "ton" in value else 1))


def parse_dimensions(value):
    factor = 1000 if value.endswith(" m") else 1
    numbers = [float(n) * factor for n in re.findall(NUM, plain(value))]
    if len(numbers) != 3:
        raise ValueError(f"cannot read dimensions: {value}")
    return dict(zip(("length_mm", "width_mm", "height_mm"), map(fmt, numbers)))


def build(rows):
    machines = {}
    for row in rows:
        key = (row["product"], row["model"])
        machine = machines.setdefault(key, dict.fromkeys(COLUMNS, ""))
        machine.update({name: row[name] for name in ("category", "product", "model")})
        parameter, value = row["parameter"], row["value"]
        if parameter in THROUGHPUT:
            new = parse_throughput(parameter, value)
        elif parameter in MAIN_DRIVE or parameter in TOTAL_POWER:
            prefix = "main_drive" if parameter in MAIN_DRIVE else "total_power"
            low, high = parse_power(value)
            new = {f"{prefix}_max_kw": fmt(high)}
            if low is not None:
                new[f"{prefix}_min_kw"] = fmt(low)
        elif parameter in SINGLE_POWER:
            new = {SINGLE_POWER[parameter]: fmt(parse_power(value)[1])}
        elif parameter in WEIGHT:
            new = {"weight_kg": parse_weight(value)}
        elif parameter in DIMENSIONS:
            new = parse_dimensions(value)
        else:
            continue
        clash = [name for name in new if machine[name]]
        if clash:
            raise ValueError(f"{key}: two published values for {clash}")
        machine.update(new)
        if "throughput_max_kg_h" in new:
            machine["throughput_scope"] = "series" if row["product"] in SERIES_RANGE else "model"
    return list(machines.values())


def main():
    with (DATA / "machine_specs_as_published.csv").open(encoding="utf-8", newline="") as handle:
        machines = build(csv.DictReader(handle))
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(machines)
    target = DATA / "machines.csv"
    if "--check" in sys.argv[1:]:
        if target.read_text(encoding="utf-8") != buffer.getvalue():
            sys.exit("data/machines.csv is out of date; run python3 scripts/build_machines.py")
        print("data/machines.csv is up to date")
        return
    target.write_text(buffer.getvalue(), encoding="utf-8")
    print(f"{len(machines)} models written to data/machines.csv")


if __name__ == "__main__":
    main()
