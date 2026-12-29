"""Print the comparisons quoted in docs/validation.md, straight from the raw files of 2025 and 2026.

Uses DuckDB, like verify.py, and the same definition of delivered water.
"""
import sys
import tempfile

import duckdb

from verify import RAW, READ, extract

NOT_DELIVERED = "TP_PROCEDENCIA_COLETA LIKE 'PONTO DE CAPTA%' OR TP_PROCEDENCIA_COLETA LIKE 'ESTA%DE TRATAMENTO%' OR coalesce(TP_PONTO_COLETA, '') ILIKE '%desinfec%'"


def show(title, base, query):
    print("\n" + title)
    answer = base.execute(query)
    names = [c[0] for c in answer.description]
    for row in answer.fetchall():
        print("  " + ", ".join(f"{n}={v}" for n, v in zip(names, row)))


def main():
    with tempfile.TemporaryDirectory(dir=RAW) as folder:
        base = duckdb.connect()
        for year in (2025, 2026):
            base.execute(f"{'CREATE TABLE h AS' if year == 2025 else 'INSERT INTO h'} SELECT * FROM {READ}", {"file": extract(f"vigilancia_{year}.zip", folder)})
        base.execute(f"CREATE TABLE s AS SELECT * FROM {READ}", {"file": extract("controle_2025.zip", folder)})
        base.execute(f"""CREATE VIEW e AS SELECT NU_ANO AS year, TP_ABASTECIMENTO AS supply, TP_PROCEDENCIA_COLETA LIKE 'INTRA%' AS inside, TP_PONTO_COLETA IS NULL AS no_point,
            NU_SOLUCAO_ABASTECIMENTO AS system, TP_MOTIVO_COLETA AS reason, RESULTADO = 'PRESENTE' AS bad,
            date_diff('day', strptime(DT_COLETA[:10], '%Y/%m/%d'), strptime(DT_INCLUSAO_REGISTRO[:10], '%Y/%m/%d')) AS wait
            FROM h WHERE PARAMETRO = 'Escherichia coli' AND NOT ({NOT_DELIVERED})""")
        show("E. coli in delivered water", base, "SELECT year, supply, inside, count(*) AS samples, round(100 * avg(bad::INT), 2) AS percent, round(100 * avg(no_point::INT)) AS percent_without_collection_point FROM e GROUP BY ALL ORDER BY ALL")
        show("Inside buildings against the network, 2025, same public systems with 5 or more samples in each, weighted by samples inside", base, """
            WITH x AS (SELECT system, count(*) FILTER (inside) AS i, count(*) FILTER (inside AND bad) AS ib, count(*) FILTER (NOT inside) AS n, count(*) FILTER (NOT inside AND bad) AS nb FROM e WHERE supply = 'SAA' AND year = '2025' GROUP BY ALL)
            SELECT count(*) AS systems, round(100 * sum(ib) / sum(i), 1) AS inside, round(100 * sum(i * nb / n) / sum(i), 1) AS network FROM x WHERE i >= 5 AND n >= 5""")
        show("Health departments against suppliers, 2025, same systems with 12 or more samples on each side", base, """
            WITH h AS (SELECT system, count(*) AS n, count(*) FILTER (bad) AS b FROM e WHERE year = '2025' AND ((supply = 'SAA' AND NOT inside) OR supply = 'SAC') GROUP BY ALL),
            c AS (SELECT "Código Forma de abastecimento" AS system, any_value("Tipo da Forma de Abastecimento") AS supply, sum(v) FILTER (f LIKE '%analisadas%') AS n, coalesce(sum(v) FILTER (f LIKE '%presen%'), 0) AS b
              FROM (SELECT *, "Campo" AS f, CAST(replace("Valor", ',', '.') AS DOUBLE) AS v FROM s WHERE "Parâmetro" = 'Escherichia coli' AND upper("Ponto de Monitoramento") IN ('SISTEMA DE DISTRIBUIÇÃO', 'PONTO DE CONSUMO')) GROUP BY system)
            SELECT supply, count(*) AS systems, sum(h.b) AS health_failed, sum(h.n) AS health_samples, round(100 * sum(h.b) / sum(h.n), 2) AS health_percent, sum(c.b)::INT AS supplier_failed, sum(c.n)::INT AS supplier_samples, round(100 * sum(c.b) / sum(c.n), 2) AS supplier_percent,
              count(*) FILTER (h.b > 0) AS health_found, count(*) FILTER (h.b > 0 AND c.b = 0) AS of_those_supplier_reported_none
            FROM h JOIN c USING (system) WHERE h.n >= 12 AND c.n >= 12 GROUP BY supply ORDER BY supply""")
        show("Days from sample to publication", base, "SELECT year, median(wait) AS half, quantile_cont(wait, 0.9) AS nine_in_ten FROM e GROUP BY year ORDER BY year")
        show("Reason for sampling the public network", base, "SELECT reason, count(*) AS samples FROM e WHERE supply = 'SAA' AND NOT inside GROUP BY reason ORDER BY samples DESC")
        show("Coherence", base, """WITH x AS (SELECT max(RESULTADO) FILTER (PARAMETRO = 'Escherichia coli') AS e, max(RESULTADO) FILTER (PARAMETRO = 'Coliformes totais') AS c FROM h GROUP BY CO_MUNICIPIO_IBGE, NU_AMOSTRA, DT_COLETA, HR_COLETA, NU_SOLUCAO_ABASTECIMENTO)
            SELECT count(*) FILTER (e = 'PRESENTE' AND c IS NOT NULL) AS ecoli_present_with_coliforms_tested, count(*) FILTER (e = 'PRESENTE' AND c = 'AUSENTE') AS contradictions FROM x""")


if __name__ == "__main__":
    sys.exit(main())
