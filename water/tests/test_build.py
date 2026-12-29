from collections import defaultdict
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).parent.parent / "pipeline"))
from build import Town, group, low_chlorine, report, tally, town_code


def row(**change):
    base = {"PARAMETRO": "Escherichia coli", "TP_ABASTECIMENTO": "SAA", "TP_PROCEDENCIA_COLETA": "SISTEMA DE DISTRIBUIÇÃO",
            "CO_MUNICIPIO_IBGE": "350010", "DT_COLETA": "2026/03/05 00:00:00.000000000", "RESULTADO": "AUSENTE",
            "DS_LOCAL": "SITIO FULANO DE TAL", "NO_LOCAL": "CASA DE FULANO"}
    return base | change


def place(code, name, uf):
    return {"id": code, "nome": name, "microrregiao": {"mesorregiao": {"UF": {"sigla": uf}}}}


class Build(unittest.TestCase):
    def run_rows(self, *rows):
        towns, skipped = defaultdict(Town), defaultdict(int)
        tally(rows, towns, skipped)
        return towns, skipped

    def test_groups(self):
        self.assertEqual(group("SAA", "SISTEMA DE DISTRIBUIÇÃO"), "network")
        self.assertEqual(group("SAA", "INTRA-DOMICILIAR / INTRA-PREDIAL"), "building")
        self.assertEqual(group("SAI", "SOLUÇÃO ALTERNATIVA"), "private")
        self.assertIsNone(group("SAA", "PONTO DE CAPTAÇÃO(ÁGUA SUPERFICIAL OU SUBTERRÂNEA)"))
        self.assertIsNone(group("SAC", "ESTAÇÃO DE TRATAMENTO DE ÁGUA"))

    def test_raw_water_never_counts_as_a_failure(self):
        towns, skipped = self.run_rows(row(TP_PROCEDENCIA_COLETA="PONTO DE CAPTAÇÃO(X)", RESULTADO="PRESENTE"))
        self.assertFalse(towns)
        self.assertEqual(sum(skipped.values()), 1)

    def test_counts_and_dates(self):
        towns, _ = self.run_rows(row(), row(RESULTADO="PRESENTE", DT_COLETA="2026/01/02 00:00"), row(PARAMETRO="pH", RESULTADO="7"))
        town = towns["350010"]
        self.assertEqual(town.years["2026"]["network"], [2, 1])
        self.assertEqual((town.last, town.last_bad), ("2026-03-05", "2026-01-02"))

    def test_unexpected_result_stops(self):
        with self.assertRaises(ValueError):
            self.run_rows(row(RESULTADO="TALVEZ"))

    def test_chlorine(self):
        self.assertEqual([low_chlorine(v) for v in ("0,19", "0,2", "MENOR_LQ", "", "1.5")], [True, False, True, None, None])

    def test_federal_district_is_one_town(self):
        self.assertEqual(town_code("530180"), "530010")

    def test_silent_towns_stay_and_addresses_do_not(self):
        towns, _ = self.run_rows(row(RESULTADO="PRESENTE"))
        records = report(towns, [place(3500105, "Adamantina", "SP"), place(2100055, "Açailândia", "MA")], [2026])
        silent = next(r for r in records if r["uf"] == "MA")
        self.assertEqual((silent["last"], silent["ecoli"]), (None, {}))
        self.assertNotIn("FULANO", json.dumps(records))

    def test_unknown_code_stops(self):
        towns, _ = self.run_rows(row(CO_MUNICIPIO_IBGE="999999"))
        with self.assertRaises(ValueError):
            report(towns, [place(3500105, "Adamantina", "SP")], [2026])


if __name__ == "__main__":
    unittest.main()
