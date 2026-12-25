# Plastic recycling machine specifications

Specifications for 186 plastic recycling machines as CSV files, from shredders and granulators to pelletizers and balers, with utility figures for three washing lines and two small command-line tools. The repository is maintained by [Energycle](https://www.energycle.com/), which makes the machines. The figures are the manufacturer's own, read from its product pages on 25 December 2026. They are not independent test results.

## Data

| File | Rows | Contents |
| :--- | ---: | :--- |
| [`machines.csv`](data/machines.csv) | 186 | One row per model with throughput, power, weight and size as numbers |
| [`machine_specs_as_published.csv`](data/machine_specs_as_published.csv) | 1,078 | The model table of each product page as text, in the page's own wording |
| [`washing_lines.csv`](data/washing_lines.csv) | 12 | Power, floor area, staff, water, air and steam for three complete washing lines |
| [`calculator_defaults.csv`](data/calculator_defaults.csv) | 10 | Default inputs of the profit calculator, with their usual ranges |
| [`calculator_equipment.csv`](data/calculator_equipment.csv) | 30 | Equipment sizes and price ranges used by the calculator |
| [`sources.csv`](data/sources.csv) | 49 | The product page behind each product |

[`datapackage.json`](datapackage.json) describes every column, in the [Data Package](https://datapackage.org/) format.

The models by category:

| Category | Models | Products |
| :--- | ---: | :--- |
| Pelletizers | 48 | BOPP film pelletizing line; cutter-compactor pelletizing line; EPS foam pelletizing line; EVA foam pelletizing line; PET flake single-screw pelletizer; PP meltblown pelletizing line; PP/PE film pelletizer; plastic film agglomerator; rigid PP/HDPE flake pelletizer; single-screw pelletizer; twin-screw compounding line |
| Shredders | 41 | double-shaft shredder; drawer single-shaft shredder; HDPE pipe shredder; heavy-duty metal shredder; PE/PP film shredder; rigid plastic shredder; single-shaft shredder; textile shredder; waste wood shredder |
| Separation and water | 19 | disc separator; dissolved air flotation unit; eddy current separator; lamella clarifier |
| Balers | 15 | fully automatic horizontal baler; semi-automatic horizontal baler; vertical PET bottle and can baler; vertical fiber and textile baler |
| Granulators | 15 | extra-large rigid plastic granulator; horizontal tray and sheet crusher; vertical pipe and profile crusher; wet plastic granulator |
| Dryers and dewatering | 12 | film centrifugal dryer; film squeezer and densifier; rigid flake centrifugal dryer; thermal dryer |
| Auxiliary | 10 | air-cooled chiller; automatic knife grinder |
| Conveyors | 9 | belt conveyor; screw conveyor |
| EPS foam | 6 | EPS cold compactor; EPS hot-melt densifier |
| Pulverizers | 6 | micronize grinding system; PVC pulverizer |
| Tire recycling | 5 | tire debeading machine; tire recycling line |

### Before you use the numbers

- **Empty cells** mean there is no figure that fits the column. Check the text table: a tire debeading machine, for example, is rated in tires per hour. Throughput in kg/h is known for 142 models and main drive power for 155.
- **Throughput** depends on the material, the screen and the moisture, and the pages often mark it as approximate. The figures for the fully automatic balers are for cardboard. If `throughput_scope` is `series`, the page gives one range for the whole series, so don't use it to compare models.
- **Main drive power** adds two main motors together. It leaves out crushers, fans, heaters and hydraulics. Compactor motors and heating have their own columns, and a film pelletizer's compactor can add more than half of the extruder power again. All of these are installed power, not consumption.
- **Model names repeat.** SJ-120 is both a PET flake pelletizer and a single-screw pelletizer, so join tables on `product` and `model`.
- **Left out:** warranty and CE rows, placeholders such as "Contact for specs", and secondary tables outside the model table. The overall size of the RTM-1500LF11042 baler is also missing, because the page gives a height below that of its own baling chamber.

The numeric table is built from the text table by [`scripts/build_machines.py`](scripts/build_machines.py), which shows how each notation is read.

## Tools

Both tools need Python 3.9 or later and nothing else.

```bash
git clone https://github.com/Energycle/Energycle.git
cd Energycle
```

### Find a machine

```console
$ python3 tools/find_machines.py shredder --throughput 1000 --max-power 60
Product                    Model         Throughput kg/h  Drive kW  Weight kg
-------------------------  ------------  ---------------  --------  ---------
Double-shaft shredder      ERMDS800      800-1200         44        6500
Double-shaft shredder      ERMDS1000     1000-1500        60        7500
Heavy-duty metal shredder  RTM-57120     1200             55        9500
PE/PP film shredder        L36100        1200             55        8000
Rigid plastic shredder     ERM-1200-SHD  1200             55        -
Waste wood shredder        ERM-800       1000             44        -

6 models
Not checked, because a figure is missing: 3 models (Textile shredder)
```

`--throughput` finds the models whose published range covers the figure. If a page gives one figure instead of a range, the tool accepts anything from half of it up to the full figure. `--max-power` counts the main drive and the compactor. `--list` shows the product names.

### Estimate profit and payback

```console
$ python3 tools/recycling_profit.py calc hdpe pellets --electricity 0.14
hdpe -> pellets

Inputs (* = set by you)
  throughput                 500 kg/h
  shifts                       2 per day
  hours                        8 h
  days                        22 per month
  uptime                      85 %
  impurity                    12 %
  loss                       3.5 %
  feed-price                 250 US$/t
  product-price              950 US$/t
* electricity               0.14 US$/kWh
  wage                       500 US$/month
  workers                      6 per shift
  energy                     430 kWh/t
  other-cost                  25 US$/t

Per month
  Feedstock                  149.6 t
  Product                    127.0 t
  Revenue                 US$120,688
    feedstock             -US$37,400
    electricity            -US$9,006
    labor                  -US$6,000
    other                  -US$3,740
  Gross profit             US$64,542

Per tonne of product
  Yield                       84.9 %
  Break-even price            US$442
  Gross margin                53.5 %

Equipment
  Suggested           Medium washing and pelletizing line
  Budget, FOB China   US$200,000 to US$300,000

Payback at full output
  At these prices     3.4 to 5.6 months
  Selling price -10%  4.2 to 6.9 months

This is an estimate at full output from the first day. For a complete new plant, plan on
18-36 months to allow for ramp-up and market swings.

Gross profit is before depreciation, rent, freight and tax. Payback covers the machines
plus 10-20% for installation. It leaves out freight, duty, building, permits and working
capital.
```

`recycling_profit.py list` shows the materials and products it covers, `calc --help` explains every input, and `--json` prints unrounded results. The [web version](https://www.energycle.com/plastic-recycling-profit-calculator/) uses the same formulas:

- product = feedstock × (1 − impurity) × (1 − process loss)
- gross profit = product × selling price − feedstock − electricity − labor − other costs
- payback = (equipment price + 10–20% for installation) ÷ monthly gross profit

Treat the result as a first check, not a business plan:

- **Set your own wage and prices first.** The default wage is US$500 a month. The web version uses US$6,300 for Europe and US$8,000 for North America, and at those wages the example above makes a loss.
- **Check the energy figure.** The defaults are estimates. For a rough check, take installed power ÷ capacity × 0.7, which assumes that the motors run at 70% of their rated load on average. The rigid plastic line in `washing_lines.csv` then comes to 129–227 kWh/t, which fits the default of 180 for `hdpe flakes`. The hot-washing HDPE bottle line comes to 245–350 kWh/t at 500–2,000 kg/h and needs more staff than the default, so set `--energy` and `--workers` for it.
- **Payback assumes full output from the first day.** For a complete new plant, plan on 18–36 months.

## Contributing

If a figure is wrong or missing, open an issue with the product, model and parameter. To change the data, edit `machine_specs_as_published.csv`, run the build script, then run the tests:

```bash
python3 scripts/build_machines.py
python3 -m unittest discover -s tests
```

## License and citation

Code and data are under the [MIT License](LICENSE). GitHub's "Cite this repository" button uses [`CITATION.cff`](CITATION.cff).
