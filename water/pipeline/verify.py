"""Recount everything a second way and compare with data/out.

Uses DuckDB (pip install duckdb): another CSV reader and the rules written again in SQL.
Shares no code with build.py. Exits with an error on any difference.
"""
from collections import Counter
import json
from pathlib import Path
import sys
import tempfile
import zipfile

import duckdb

ROOT = Path(__file__).parent.parent
RAW, OUT = ROOT / "data" / "raw", ROOT / "data" / "out"
SQL = """
WITH base AS (
  SELECT CASE WHEN CO_MUNICIPIO_IBGE LIKE '53%' THEN '530010' ELSE CO_MUNICIPIO_IBGE END AS town, PARAMETRO AS what, upper(trim(RESULTADO)) AS result,
    (CO_MUNICIPIO_IBGE, NU_AMOSTRA, DT_COLETA[:10], HR_COLETA, NU_SOLUCAO_ABASTECIMENTO) AS sample,
    CASE TP_ABASTECIMENTO WHEN 'SAC' THEN 2 WHEN 'SAI' THEN 3 WHEN 'CARRO-PIPA' THEN 4 ELSE CASE WHEN starts_with(TP_PROCEDENCIA_COLETA, 'INTRA') THEN 1 ELSE 0 END END AS place,
    TRY_CAST(replace(CASE upper(trim(RESULTADO)) WHEN 'MENOR_LD' THEN LD ELSE LQ END, ',', '.') AS DOUBLE) AS lim
  FROM read_csv($file, delim=';', quote='"', header=true, all_varchar=true, encoding='latin-1', nullstr='', strict_mode=true)
  WHERE TP_PROCEDENCIA_COLETA NOT LIKE 'PONTO DE CAPTA%' AND TP_PROCEDENCIA_COLETA NOT LIKE 'ESTA%DE TRATAMENTO%'),
v AS (SELECT *, result IN ('MENOR_LD','MENOR_LQ') AS below, TRY_CAST(replace(CASE WHEN regexp_full_match(result, '[0-9]+(,[0-9]+)?') THEN result END, ',', '.') AS DOUBLE) AS n FROM base),
spared AS (SELECT DISTINCT sample FROM v WHERE (what LIKE 'Cloro residual combinado%' AND n >= 2) OR (what LIKE 'Di_xido de Cloro%' AND n >= 0.2))
SELECT town, place, key, count(*), count(*) FILTER (bad) FROM (
  SELECT town, place, CASE what WHEN 'Escherichia coli' THEN 'ecoli' WHEN 'Coliformes totais' THEN 'coliforms' WHEN 'Cloro residual livre (mg/L)' THEN 'chlorine' WHEN 'Turbidez (uT)' THEN 'turbidity' WHEN 'Fluoreto (mg/L)' THEN 'fluoride' END AS key,
    CASE WHEN what IN ('Escherichia coli','Coliformes totais') THEN result = 'PRESENTE'
         WHEN what LIKE 'Cloro residual livre%' THEN CASE WHEN (below AND lim <= 0.2) OR n < 0.2 THEN sample NOT IN (SELECT sample FROM spared) WHEN n <= 20 THEN false END
         WHEN what LIKE 'Turbidez%' THEN CASE WHEN below AND lim > 5 THEN NULL WHEN below THEN false WHEN n <= 1000 THEN n > 5 END
         WHEN what LIKE 'Fluoreto%' THEN CASE WHEN below AND lim > 1.5 THEN NULL WHEN below THEN false WHEN n <= 10 THEN n > 1.5 END END AS bad
  FROM v) WHERE key IS NOT NULL AND bad IS NOT NULL GROUP BY ALL"""


def recount(year):
    with tempfile.TemporaryDirectory(dir=RAW) as folder, zipfile.ZipFile(RAW / f"vigilancia_{year}.zip") as archive:
        file = archive.extract(archive.namelist()[0], folder)
        return {(t, g, k): [n, b] for t, g, k, n, b in duckdb.execute(SQL, {"file": file}).fetchall()}


def main(years):
    index = json.loads((OUT / "index.json").read_text(encoding="utf-8"))
    towns = [t for file in sorted((OUT / "uf").glob("*.json")) for t in json.loads(file.read_text(encoding="utf-8"))]
    wrong = 0
    for year in years:
        ours = {(t["id"][:6], g, k): c for t in towns for k, cells in t["years"].get(year, {}).items() for g, c in enumerate(cells) if c[0]}
        theirs = recount(year)
        different = [k for k in ours.keys() | theirs.keys() if ours.get(k) != theirs.get(k)]
        wrong += len(different)
        print(year, len(ours), "figures,", sum(c[0] for c in ours.values()), "results,", len(different), "different",
              [(k, ours.get(k), theirs.get(k)) for k in different[:3]], flush=True)
    checks = Counter()
    for t in towns:
        ecoli = [c for y in t["years"].values() for c in y.get("ecoli", [])]
        checks["months disagree with years"] += [sum(c[i] for c in ecoli) for i in (0, 1)] != [sum(c[i] for c in t["months"].values()) for i in (0, 1)]
        checks["more failures than samples"] += any(b > n for y in t["years"].values() for cells in y.values() for n, b in cells)
        checks["last failure without failures"] += bool(t["lastBad"]) != any(b for _, b in ecoli)
        checks["company: more failures than samples"] += any(b > n for y in t["company"].values() for n, b, _ in y.values())
        checks["follow-up out of order"] += any(not w <= e <= f or a > e for f, w, e, a in t["followUp"].values())
    checks["towns missing from the index"] = len({t["id"] for t in towns} ^ {t[0] for t in index["towns"]})
    print({k: v for k, v in checks.items()})
    return wrong + sum(checks.values())


if __name__ == "__main__":
    sys.exit(1 if main(sys.argv[1:] or [str(y) for y in range(2014, 2027)]) else 0)
