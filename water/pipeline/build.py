"""Turn the Sisagua surveillance files into small per-municipality figures.

Reads data/raw, writes data/out. The raw files hold street addresses and, for
private wells, names of residents. Nothing below municipality level is written.
"""
import csv
import io
import json
from collections import defaultdict
from pathlib import Path
import re
import sys
import zipfile

ROOT = Path(__file__).parent.parent
RAW, OUT = ROOT / "data" / "raw", ROOT / "data" / "out"
ECOLI, CHLORINE = "Escherichia coli", "Cloro residual livre (mg/L)"
# Brazilian standard: at least 0.2 mg/L of free chlorine across the distribution network.
CHLORINE_MIN = 0.2
# Order of the columns in every output row.
GROUPS = ("network", "building", "shared", "private", "truck")


def group(supply, origin):
    """Where a person would drink this water, or None for water nobody drinks yet."""
    if origin.startswith(("PONTO DE CAPTAÇÃO", "ESTAÇÃO DE TRATAMENTO")):
        return None
    if supply == "SAA":
        return "building" if origin.startswith("INTRA") else "network"
    return {"SAC": "shared", "SAI": "private", "CARRO-PIPA": "truck"}[supply]


def town_code(code):
    """Sisagua splits the Federal District into regions. IBGE counts one municipality."""
    return "530010" if code.startswith("53") else code


def low_chlorine(result):
    """True, False, or None when the value cannot be read."""
    if result in ("MENOR_LD", "MENOR_LQ"):
        return True
    if not re.fullmatch(r"\d+(,\d+)?", result):
        return None
    return float(result.replace(",", ".")) < CHLORINE_MIN


def samples(path):
    with zipfile.ZipFile(path) as archive:
        with archive.open(archive.namelist()[0]) as raw:
            rows = csv.reader(io.TextIOWrapper(raw, encoding="latin-1", newline=""), delimiter=";")
            names = next(rows)
            for row in rows:
                if len(row) != len(names):
                    raise ValueError(f"{path.name}: line {rows.line_num} has {len(row)} columns, expected {len(names)}")
                yield dict(zip(names, row))


class Town:
    def __init__(self):
        self.years = defaultdict(lambda: {g: [0, 0] for g in GROUPS})
        self.chlorine = defaultdict(lambda: [0, 0])
        self.last = self.last_bad = None


def tally(rows, towns, skipped):
    for row in rows:
        what = row["PARAMETRO"]
        if what not in (ECOLI, CHLORINE):
            continue
        where = group(row["TP_ABASTECIMENTO"], row["TP_PROCEDENCIA_COLETA"])
        if where is None:
            skipped["not drinking water: " + what] += 1
            continue
        town = towns[town_code(row["CO_MUNICIPIO_IBGE"])]
        date = row["DT_COLETA"][:10].replace("/", "-")
        year, result = date[:4], row["RESULTADO"].strip().upper()
        if what == CHLORINE:
            if where != "network":
                continue
            low = low_chlorine(result)
            if low is None:
                skipped["unreadable chlorine"] += 1
                continue
            town.chlorine[year][0] += 1
            town.chlorine[year][1] += low
            continue
        if result not in ("PRESENTE", "AUSENTE"):
            raise ValueError(f"unexpected E. coli result {result!r}")
        cell = town.years[year][where]
        cell[0] += 1
        cell[1] += result == "PRESENTE"
        town.last = max(town.last or date, date)
        if result == "PRESENTE":
            town.last_bad = max(town.last_bad or date, date)


def state(town):
    region = town.get("regiao-imediata") or {}
    small = town.get("microrregiao") or {}
    return (region.get("regiao-intermediaria") or small["mesorregiao"])["UF"]["sigla"]


def report(towns, official, years):
    """One record per official municipality, including those with no sample at all."""
    unknown = set(towns) - {str(t["id"])[:6] for t in official}
    if unknown:
        raise ValueError(f"codes missing from the IBGE list: {sorted(unknown)[:5]}")
    records = []
    for info in official:
        town = towns.get(str(info["id"])[:6]) or Town()
        records.append({
            "id": str(info["id"]), "name": info["nome"], "uf": state(info),
            "last": town.last, "lastBad": town.last_bad,
            "ecoli": {str(y): [town.years[str(y)][g] for g in GROUPS] for y in years if str(y) in town.years},
            "chlorine": {str(y): town.chlorine[str(y)] for y in years if str(y) in town.chlorine},
        })
    return sorted(records, key=lambda r: (r["uf"], r["name"]))


def country(records, years):
    total = {str(y): [[0, 0] for _ in GROUPS] for y in years}
    for record in records:
        for year, cells in record["ecoli"].items():
            for sums, cell in zip(total[year], cells):
                sums[0] += cell[0]
                sums[1] += cell[1]
    return total


def main(years):
    towns, skipped = defaultdict(Town), defaultdict(int)
    for year in years:
        tally(samples(RAW / f"vigilancia_{year}.zip"), towns, skipped)
    records = report(towns, json.loads((RAW / "ibge.json").read_text(encoding="utf-8")), years)
    data = {
        "source": "https://dadosabertos.saude.gov.br/dataset/sisagua-vigilancia-parametros-basicos",
        "license": "CC BY", "years": years, "groups": GROUPS, "through": max(r["last"] or "" for r in records),
        "brazil": country(records, years), "towns": records,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "water.json").write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    silent = [r for r in records if not r["last"]]
    print(f"{len(records)} municipalities, {len(silent)} without a sample in {years[0]}-{years[-1]}, data through {data['through']}")
    for year, cells in data["brazil"].items():
        print(year, {g: f"{bad}/{n} {100 * bad / n:.1f}%" for g, (n, bad) in zip(GROUPS, cells) if n})
    print("left out", dict(skipped))


if __name__ == "__main__":
    main([int(y) for y in sys.argv[1:]] or [2024, 2025, 2026])
