"""Count everything a second time and compare with data/out.

Uses DuckDB (pip install duckdb): another CSV reader, and the rules written again in SQL.
It shares no code with build.py, so it finds mistakes in the counting. It applies the same
rules, so it cannot show that a rule is right. Exits with an error on any difference.
"""
import json
from pathlib import Path
import sys
import tempfile
import zipfile

import duckdb

ROOT = Path(__file__).parent.parent
RAW, OUT = ROOT / "data" / "raw", ROOT / "data" / "out"
READ = "read_csv($file, delim=';', quote='\"', header=true, all_varchar=true, encoding='latin-1', nullstr='', strict_mode=true)"
TOWN = "CASE WHEN {0} LIKE '53%' THEN '530010' ELSE {0} END"
SAMPLES = f"""CREATE OR REPLACE TEMP TABLE v AS SELECT *,
    result IN ('MENOR_LD','MENOR_LQ') AS below,
    TRY_CAST(CASE WHEN regexp_full_match(result, '[0-9]+([,.][0-9]*)?|[,.][0-9]+') THEN rtrim(replace(result, ',', '.'), '.') END AS DOUBLE) AS n,
    TRY_CAST(replace(CASE result WHEN 'MENOR_LD' THEN LD ELSE LQ END, ',', '.') AS DOUBLE) AS lim,
    CASE place WHEN 4 THEN 0.5 ELSE 0.2 END AS least
  FROM (SELECT {TOWN.format('CO_MUNICIPIO_IBGE')} AS town, PARAMETRO AS what, coalesce(upper(trim(RESULTADO)), '') AS result, LD, LQ,
      replace(DT_COLETA[:10], '/', '-') AS day, (CO_MUNICIPIO_IBGE, NU_AMOSTRA, DT_COLETA[:10], HR_COLETA, NU_SOLUCAO_ABASTECIMENTO) AS sample,
      CASE TP_ABASTECIMENTO WHEN 'SAC' THEN 2 WHEN 'SAI' THEN 3 WHEN 'CARRO-PIPA' THEN 4 ELSE CASE WHEN starts_with(TP_PROCEDENCIA_COLETA, 'INTRA') THEN 1 ELSE 0 END END AS place
    FROM {READ}
    WHERE TP_PROCEDENCIA_COLETA NOT LIKE 'PONTO DE CAPTA%' AND TP_PROCEDENCIA_COLETA NOT LIKE 'ESTA%DE TRATAMENTO%'
      AND coalesce(TP_PONTO_COLETA, '') NOT ILIKE '%desinfec%')"""
CELLS = """
WITH spared AS (SELECT DISTINCT sample FROM v WHERE (what LIKE 'Cloro residual combinado%' AND n >= 2) OR (what LIKE 'Di_xido de Cloro%' AND n >= 0.2)),
judged AS (
  SELECT town, place, CASE what WHEN 'Escherichia coli' THEN 'ecoli' WHEN 'Coliformes totais' THEN 'coliforms' WHEN 'Cloro residual livre (mg/L)' THEN 'chlorine' WHEN 'Turbidez (uT)' THEN 'turbidity' WHEN 'Fluoreto (mg/L)' THEN 'fluoride' END AS key, n,
    CASE WHEN what IN ('Escherichia coli','Coliformes totais') THEN result = 'PRESENTE'
         WHEN what LIKE 'Cloro residual livre%' THEN CASE WHEN (below AND lim <= least) OR n < least THEN place = 4 OR sample NOT IN (SELECT sample FROM spared) WHEN n <= 20 THEN false END
         WHEN what LIKE 'Turbidez%' THEN CASE WHEN below AND lim > 5 THEN NULL WHEN below THEN false WHEN n <= 1000 THEN n > 5 END
         WHEN what LIKE 'Fluoreto%' THEN CASE WHEN below AND lim > 1.5 THEN NULL WHEN below THEN false WHEN n <= 10 THEN n > 1.5 END END AS bad
  FROM v),
known AS (SELECT * FROM judged WHERE key IS NOT NULL AND bad IS NOT NULL)
SELECT town, place, key, count(*), count(*) FILTER (bad) FROM known GROUP BY ALL
UNION ALL SELECT town, place, 'chlorineHigh', count(*), count(*) FILTER (n > 5) FROM known WHERE key = 'chlorine' GROUP BY ALL"""
MONTHS = "SELECT town, day[:7], count(*), count(*) FILTER (result = 'PRESENTE') FROM v WHERE what = 'Escherichia coli' GROUP BY ALL"
DATES = "SELECT town, max(day), max(day) FILTER (result = 'PRESENTE') FROM v WHERE what = 'Escherichia coli' GROUP BY ALL"
SUPPLIERS = f"""
SELECT town, kind, sum(value) FILTER (field LIKE '%analisadas%')::INT, coalesce(sum(value) FILTER (field LIKE '%presen%'), 0)::INT, count(DISTINCT month) FILTER (field LIKE '%analisadas%' AND value > 0)
FROM (SELECT {TOWN.format('"Código IBGE"')} AS town, CASE "Tipo da Forma de Abastecimento" WHEN 'SAA' THEN 'network' ELSE 'shared' END AS kind, "Campo" AS field, trunc(CAST(replace("Valor", ',', '.') AS DOUBLE)) AS value, "Mês de referência" AS month
  FROM {READ} WHERE "Parâmetro" = 'Escherichia coli' AND upper("Ponto de Monitoramento") IN ('SISTEMA DE DISTRIBUIÇÃO', 'PONTO DE CONSUMO')) GROUP BY ALL"""


def compare(title, ours, theirs):
    different = [k for k in ours.keys() | theirs.keys() if ours.get(k) != theirs.get(k)]
    print(f"{title}: {len(ours)} figures, {len(different)} different", [(k, ours.get(k), theirs.get(k)) for k in different[:3]] or "", flush=True)
    return len(different)


def extract(name, folder):
    with zipfile.ZipFile(RAW / name) as archive:
        return archive.extract(archive.namelist()[0], folder)


def main():
    index = json.loads((OUT / "index.json").read_text(encoding="utf-8"))
    towns = {t["id"][:6]: t for file in sorted((OUT / "uf").glob("*.json")) for t in json.loads(file.read_text(encoding="utf-8"))}
    official = {str(t["id"]): t["nome"] for t in json.loads((RAW / "ibge.json").read_text(encoding="utf-8"))}
    wrong, dates, months, national, results = 0, {}, {}, {}, 0
    base = duckdb.connect()
    for year in map(str, index["years"]):
        with tempfile.TemporaryDirectory(dir=RAW) as folder:
            base.execute(SAMPLES, {"file": extract(f"vigilancia_{year}.zip", folder)})
            cells = {(t, g, k): [n, b] for t, g, k, n, b in base.execute(CELLS).fetchall()}
            months |= {(t, m): [n, b] for t, m, n, b in base.execute(MONTHS).fetchall()}
            for t, last, bad in base.execute(DATES).fetchall():
                old = dates.get(t, ("", ""))
                dates[t] = (max(old[0], last), max(old[1], bad or ""))
            if (RAW / f"controle_{year}.zip").exists() and year in index["companyBrazil"]:
                rows = base.execute(SUPPLIERS, {"file": extract(f"controle_{year}.zip", folder)}).fetchall()
                theirs = {(t, k): [n, b, m] for t, k, n, b, m in rows}
                wrong += compare(f"{year} suppliers", {(c, k): v for c, t in towns.items() for k, v in t["company"].get(year, {}).items()}, theirs)
                wrong += compare(f"{year} suppliers, Brazil", {k: v for k, v in index["companyBrazil"][year].items()},
                                 {k: [sum(v[i] for (_, w), v in theirs.items() if w == k) for i in (0, 1)] for k in ("network", "shared")})
        wrong += compare(year, {(c, g, k): v for c, t in towns.items() for k, row in t["years"].get(year, {}).items() for g, v in enumerate(row) if v[0]}, cells)
        for (_, g, k), (n, b) in cells.items():
            total = national.setdefault((year, k, g), [0, 0])
            total[0] += n
            total[1] += b
            results += n if k != "chlorineHigh" else 0
    wrong += compare("Brazil", {(y, k, g): v for y, t in index["brazil"].items() for k, row in t.items() for g, v in enumerate(row) if v[0]}, national)
    wrong += compare("months", {(c, m): v for c, t in towns.items() for m, v in t["months"].items()}, months)
    wrong += compare("dates", {c: (t["last"], t["lastBad"] or "") for c, t in towns.items() if t["last"]}, dates)
    wrong += compare("names", {t["id"]: t["name"] for t in towns.values()}, official)
    recent = {}
    for (code, month), cell in months.items():
        if month[:4] in index["recentYears"]:
            recent[code] = [x + y for x, y in zip(recent.get(code, [0, 0]), cell)]
    wrong += compare("index rows", {r[0]: r[1:] for r in index["towns"]},
                     {t["id"]: [official[t["id"]], t["uf"], *(d or None for d in dates.get(c, ("", ""))), *recent.get(c, [0, 0])] for c, t in towns.items()})
    print(f"{results} results read, {wrong} differences")
    return wrong


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
