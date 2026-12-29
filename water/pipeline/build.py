"""Turn the Sisagua files into small per-municipality figures.

Reads data/raw, writes data/out. The raw files hold street addresses and, for
private wells, names of residents. Nothing below municipality level is written.
"""
import argparse
import csv
import hashlib
import io
import json
from collections import Counter, defaultdict
from multiprocessing import Pool
from pathlib import Path
import re
import zipfile

ROOT = Path(__file__).parent.parent
RAW, OUT = ROOT / "data" / "raw", ROOT / "data" / "out"
FIRST_COMPANY_YEAR = 2023
# Where a person would drink the water. Order of the rows in every output table.
GROUPS = ("network", "building", "shared", "private", "truck")
# Limits of Portaria GM/MS 888/2021. Order of the columns after the group.
PARAMETERS = {
    "Escherichia coli": "ecoli", "Coliformes totais": "coliforms", "Cloro residual livre (mg/L)": "chlorine",
    "Turbidez (uT)": "turbidity", "Fluoreto (mg/L)": "fluoride",
}
# chlorineHigh is a second look at the same chlorine results: above the maximum of 5 mg/L.
KEYS = (*PARAMETERS.values(), "chlorineHigh")
CHLORINE_MAX = 5
# Water trucks must carry more chlorine than a pipe.
CHLORINE_MIN = {"truck": 0.5}
# Collection points before the water leaves the treatment, whatever the kind of supply.
NOT_YET_DELIVERED = ("Pós-filtração/pré-desinfecção", "Água pós-filtração/pré-desinfecção", "Saída de tratamento/pós-desinfecção")
# A low free chlorine is acceptable when the same sample has enough of another disinfectant.
OTHER_DISINFECTANT = {"Cloro residual combinado (mg/L)": 2.0, "Dióxido de Cloro (mg/L)": 0.2}
# Anything above is a typing error such as 999 or a lost decimal comma, not a measurement.
PLAUSIBLE = {"chlorine": 20, "turbidity": 1000, "fluoride": 10}


def group(supply, origin, point=""):
    """Where a person would drink this water, or None for water still at the source or the treatment."""
    if origin.startswith(("PONTO DE CAPTAÇÃO", "ESTAÇÃO DE TRATAMENTO")) or point in NOT_YET_DELIVERED:
        return None
    if supply == "SAA":
        return "building" if origin.startswith("INTRA") else "network"
    return {"SAC": "shared", "SAI": "private", "CARRO-PIPA": "truck"}[supply]


def town_code(code):
    """Sisagua splits the Federal District into regions. IBGE counts one municipality."""
    return "530010" if code.startswith("53") else code


def number(text):
    """A written measurement, or None."""
    return float(text.replace(",", ".")) if re.fullmatch(r"\d+([,.]\d*)?|[,.]\d+", text) else None


def failed(key, text, limit="", least=0.2):
    """True when the result breaks the standard, None when it cannot be judged.

    limit is the detection or quantification limit that goes with MENOR_LD and MENOR_LQ.
    least is the minimum of free chlorine for this kind of supply.
    """
    if key in ("ecoli", "coliforms"):
        if text not in ("PRESENTE", "AUSENTE"):
            raise ValueError(f"unexpected {key} result {text!r}")
        return text == "PRESENTE"
    if text in ("MENOR_LD", "MENOR_LQ"):
        # "Below 2.0 mg/L" does not show that chlorine was below 0.2, nor "below 10 uT" that turbidity met the standard.
        most = number(limit)
        if key == "chlorine":
            return True if most is not None and most <= least else None
        return None if most is not None and most > {"turbidity": 5, "fluoride": 1.5}[key] else False
    value = number(text)
    if value is None or value > PLAUSIBLE[key]:
        return None
    return {"chlorine": value < least, "turbidity": value > 5, "fluoride": value > 1.5}[key]


def rows(path):
    """Header positions first, then every row. A row of the wrong width stops the build."""
    with zipfile.ZipFile(path) as archive, archive.open(archive.namelist()[0]) as raw:
        lines = csv.reader(io.TextIOWrapper(raw, encoding="latin-1", newline=""), delimiter=";")
        header = next(lines)
        yield {name.strip('"'): i for i, name in enumerate(header)}
        for row in lines:
            if len(row) != len(header):
                raise ValueError(f"{path.name}: line {lines.line_num} has {len(row)} columns, expected {len(header)}")
            yield row


def surveillance(lines):
    """Counts of one year of health department samples."""
    at = next(lines)
    counts = defaultdict(lambda: [0, 0])
    months, reasons, skipped, dates = defaultdict(lambda: [0, 0]), Counter(), Counter(), {}
    spared, low = set(), []
    columns = [at[c] for c in ("PARAMETRO", "TP_ABASTECIMENTO", "TP_PROCEDENCIA_COLETA", "CO_MUNICIPIO_IBGE", "DT_COLETA",
                               "RESULTADO", "NU_AMOSTRA", "HR_COLETA", "NU_SOLUCAO_ABASTECIMENTO", "TP_PONTO_COLETA", "TP_MOTIVO_COLETA", "LD", "LQ")]
    for row in lines:
        what, supply, origin, code, day, result, sample, hour, system, point, reason, ld, lq = (row[i] for i in columns)
        key = PARAMETERS.get(what)
        if key is None and what not in OTHER_DISINFECTANT:
            continue
        where = group(supply, origin, point)
        if where is None:
            skipped["at the source or treatment, " + (key or "other")] += 1
            continue
        town, day, result = town_code(code), day[:10].replace("/", "-"), result.strip().upper()
        identity = (code, sample, day, hour, system)
        if key is None:
            value = number(result)
            if value is not None and value >= OTHER_DISINFECTANT[what]:
                spared.add(identity)
            continue
        bad = failed(key, result, ld if result == "MENOR_LD" else lq, CHLORINE_MIN.get(where, 0.2))
        if bad is None:
            skipped["unreadable " + key] += 1
            continue
        cell = counts[town, where, key]
        cell[0] += 1
        cell[1] += bad
        if key == "chlorine":
            cell = counts[town, where, "chlorineHigh"]
            cell[0] += 1
            cell[1] += (number(result) or 0) > CHLORINE_MAX
        if key == "chlorine" and bad and where != "truck":
            low.append((identity, town, where))
        if key == "ecoli":
            reasons[reason] += 1
            month = months[town, day[:7]]
            month[0] += 1
            month[1] += bad
            seen = dates.get(town, (None, None))
            dates[town] = (max(seen[0] or day, day), max(seen[1] or day, day) if bad else seen[1])
    for identity, town, where in low:
        if identity in spared:
            counts[town, where, "chlorine"][1] -= 1
            skipped["low free chlorine, other disinfectant present"] += 1
    return {"counts": dict(counts), "months": dict(months), "dates": dates, "reasons": reasons, "skipped": skipped}


def company(lines):
    """E. coli totals that the suppliers themselves report, one year, water at the point of use."""
    at = next(lines)
    columns = [at[c] for c in ("Parâmetro", "Tipo da Forma de Abastecimento", "Ponto de Monitoramento", "Código IBGE", "Campo", "Valor", "Mês de referência")]
    totals, reported = defaultdict(lambda: [0, 0]), defaultdict(set)
    for row in lines:
        what, supply, point, code, field, value, month = (row[i] for i in columns)
        if what != "Escherichia coli" or point.upper() not in ("SISTEMA DE DISTRIBUIÇÃO", "PONTO DE CONSUMO"):
            continue
        slot = 0 if "analisadas" in field else 1 if "presença" in field else None
        if slot is None:
            continue
        where = {"SAA": "network", "SAC": "shared"}[supply]
        # A few entries hold a fraction of a sample. Only whole samples count.
        amount = int(float(value.replace(",", ".")))
        totals[town_code(code), where][slot] += amount
        if slot == 0 and amount:
            reported[town_code(code), where].add(int(month))
    return {k: [*v, len(reported[k])] for k, v in totals.items()}


def read_year(job):
    kind, year = job
    path = RAW / f"{'vigilancia' if kind == 'health' else 'controle'}_{year}.zip"
    return job, (surveillance if kind == "health" else company)(rows(path))


def fingerprint(path):
    """Ties the output to one edition of a file that the ministry replaces."""
    with zipfile.ZipFile(path) as archive, open(path, "rb") as raw:
        made = "-".join(f"{part:02d}" for part in archive.infolist()[0].date_time[:3])
        return {"made": made, "sha256": hashlib.file_digest(raw, "sha256").hexdigest()}


def state(town):
    region = town.get("regiao-imediata") or {}
    return (region.get("regiao-intermediaria") or town["microrregiao"]["mesorregiao"])["UF"]["sigla"]


def assemble(health, companies, official):
    """One record per official municipality, including those with no sample at all."""
    codes = {str(t["id"])[:6] for t in official}
    used = {t for y in health.values() for t, *_ in y["counts"]} | {t for y in companies.values() for t, _ in y}
    if used - codes:
        raise ValueError(f"codes missing from the IBGE list: {sorted(used - codes)[:5]}")
    end = max(day for y in health.values() for day, _ in y["dates"].values())
    months = defaultdict(dict)
    for _, y in sorted(health.items()):
        for (town, month), cell in sorted(y["months"].items()):
            months[town][month] = cell
    records = []
    for info in official:
        code = str(info["id"])[:6]
        dates = [y["dates"][code] for y in health.values() if code in y["dates"]]
        years = {}
        for year, y in sorted(health.items()):
            table = {k: [y["counts"].get((code, g, k), [0, 0]) for g in GROUPS] for k in KEYS}
            table = {k: v for k, v in table.items() if any(n for n, _ in v)}
            if table:
                years[str(year)] = table
        records.append({
            "id": str(info["id"]), "name": info["nome"], "uf": state(info),
            "last": max((d[0] for d in dates), default=None), "lastBad": max((d[1] for d in dates if d[1]), default=None),
            "years": years,
            "months": months.get(code, {}),
            "company": {str(year): {g: y[code, g] for g in ("network", "shared") if (code, g) in y}
                        for year, y in sorted(companies.items()) if (code, "network") in y or (code, "shared") in y},
        })
    return sorted(records, key=lambda r: (r["uf"], r["name"])), end


def country(records):
    total = {}
    for record in records:
        for year, table in record["years"].items():
            for key, cells in table.items():
                sums = total.setdefault(year, {}).setdefault(key, [[0, 0] for _ in GROUPS])
                for into, cell in zip(sums, cells):
                    into[0] += cell[0]
                    into[1] += cell[1]
    return dict(sorted(total.items()))


def main():
    options = argparse.ArgumentParser()
    options.add_argument("first", type=int, nargs="?", default=2014)
    options.add_argument("last", type=int, nargs="?", default=2026)
    options.add_argument("--workers", type=int, default=3)
    options = options.parse_args()
    years = range(options.first, options.last + 1)
    jobs = [("health", y) for y in years] + [("company", y) for y in years if y >= FIRST_COMPANY_YEAR]
    health, companies = {}, {}
    with Pool(options.workers) as pool:
        for (kind, year), result in pool.imap_unordered(read_year, jobs):
            (health if kind == "health" else companies)[year] = result
            print("read", kind, year, flush=True)
    records, end = assemble(health, companies, json.loads((RAW / "ibge.json").read_text(encoding="utf-8")))
    skipped = sum((y["skipped"] for y in health.values()), Counter())
    recent = [str(y) for y in years][-3:]
    meta = {
        "source": "https://dadosabertos.saude.gov.br/dataset/sisagua-vigilancia-parametros-basicos", "license": "CC BY",
        "suppliersSource": "https://dadosabertos.saude.gov.br/dataset/sisagua-controle-mensal-parametros-basicos",
        "townsSource": "https://servicodados.ibge.gov.br/api/v1/localidades/municipios",
        "files": {p.name: fingerprint(p) for p in sorted(RAW.glob("*.zip")) if re.fullmatch(r"(vigilancia|controle)_(\d{4})\.zip", p.name) and int(p.name[-8:-4]) in years
                  and (p.name[0] == "v" or int(p.name[-8:-4]) >= FIRST_COMPANY_YEAR)},
        "columns": {"cell": ["samples", "failed"], "company": ["samples", "failed", "months reported"],
                    "towns": ["IBGE code", "name", "state", "last E. coli sample", "last with E. coli", "samples in recentYears", "failed in recentYears"]},
        "groups": GROUPS, "years": list(years), "through": end, "recentYears": recent, "brazil": country(records),
        "companyBrazil": {str(y): {g: [sum(v[i] for (_, w), v in t.items() if w == g) for i in (0, 1)] for g in ("network", "shared")} for y, t in sorted(companies.items())},
        "reasons": {str(y): h["reasons"] for y, h in sorted(health.items())}, "leftOut": skipped,
        "towns": [[r["id"], r["name"], r["uf"], r["last"], r["lastBad"],
                   *(sum(c[i] for y in recent for c in r["years"].get(y, {}).get("ecoli", [])) for i in (0, 1))] for r in records],
    }
    (OUT / "uf").mkdir(parents=True, exist_ok=True)
    write = lambda path, data: path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    write(OUT / "index.json", meta)
    for uf in sorted({r["uf"] for r in records}):
        write(OUT / "uf" / f"{uf}.json", [r for r in records if r["uf"] == uf])
    print(len(records), "municipalities, data through", end, "left out", dict(skipped))


if __name__ == "__main__":
    main()
