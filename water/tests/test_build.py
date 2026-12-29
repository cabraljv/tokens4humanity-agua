import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).parent.parent / "pipeline"))
from build import assemble, company, failed, group, number, surveillance, town_code

BASE = {"PARAMETRO": "Escherichia coli", "TP_ABASTECIMENTO": "SAA", "TP_PROCEDENCIA_COLETA": "SISTEMA DE DISTRIBUIÇÃO",
        "CO_MUNICIPIO_IBGE": "350010", "DT_COLETA": "2026/03/05 00:00:00.000000000", "RESULTADO": "AUSENTE", "NU_AMOSTRA": "1",
        "HR_COLETA": "08:00", "NU_SOLUCAO_ABASTECIMENTO": "S1", "TP_PONTO_COLETA": "", "NO_AREA": "CENTRO", "DS_LOCAL": "SITIO FULANO DE TAL",
        "TP_MOTIVO_COLETA": "Rotina", "LD": "", "LQ": ""}


def read(*changes):
    return surveillance(iter([{k: i for i, k in enumerate(BASE)}, *([*(BASE | c).values()] for c in changes)]))


def official(*towns):
    return [{"id": c, "nome": n, "microrregiao": {"mesorregiao": {"UF": {"sigla": uf}}}} for c, n, uf in towns]


class Rules(unittest.TestCase):
    def test_groups(self):
        self.assertEqual(group("SAA", "SISTEMA DE DISTRIBUIÇÃO"), "network")
        self.assertEqual(group("SAA", "INTRA-DOMICILIAR / INTRA-PREDIAL"), "building")
        self.assertEqual(group("SAI", "SOLUÇÃO ALTERNATIVA"), "private")
        self.assertIsNone(group("SAA", "PONTO DE CAPTAÇÃO(ÁGUA SUPERFICIAL OU SUBTERRÂNEA)"))
        self.assertIsNone(group("SAC", "ESTAÇÃO DE TRATAMENTO DE ÁGUA"))

    def test_chlorine(self):
        for text, limit, expected in [("0,19", "", True), ("0,2", "", False), ("5,5", "", False), ("999", "", None), ("", "", None),
                                      ("MENOR_LQ", "0,1", True), ("MENOR_LD", "2,0", None), ("MENOR_LD", "", None)]:
            self.assertIs(failed("chlorine", text, limit), expected, (text, limit))

    def test_other_limits(self):
        self.assertEqual([failed("turbidity", v) for v in ("5,0", "5,1", "MENOR_LQ")], [False, True, False])
        self.assertEqual([failed("fluoride", v) for v in ("1,5", "1,6", "70")], [False, True, None])
        self.assertIsNone(failed("turbidity", "MENOR_LQ", "10"))
        self.assertIs(failed("turbidity", "MENOR_LQ", "0,5"), False)

    def test_unexpected_ecoli_result_stops(self):
        with self.assertRaises(ValueError):
            read({"RESULTADO": "TALVEZ"})

    def test_federal_district_is_one_town(self):
        self.assertEqual(town_code("530180"), "530010")

    def test_numbers(self):
        self.assertEqual([number(v) for v in ("0,5", "0.5", "0,", ",3", "7", "", ",", "<1")], [0.5, 0.5, 0, 0.3, 7, None, None, None])

    def test_water_that_has_not_left_the_treatment(self):
        self.assertIsNone(group("SAC", "SOLUÇÃO ALTERNATIVA", "Pós-filtração/pré-desinfecção"))
        self.assertIsNone(group("SAC", "SOLUÇÃO ALTERNATIVA", "Saída de tratamento/pós-desinfecção"))
        self.assertEqual(group("SAC", "SOLUÇÃO ALTERNATIVA", "Chafariz"), "shared")


class Counting(unittest.TestCase):
    def test_raw_water_never_counts(self):
        year = read({"TP_PROCEDENCIA_COLETA": "PONTO DE CAPTAÇÃO(X)", "RESULTADO": "PRESENTE"})
        self.assertFalse(year["counts"])
        self.assertEqual(sum(year["skipped"].values()), 1)

    def test_counts_months_and_dates(self):
        year = read({}, {"RESULTADO": "PRESENTE", "DT_COLETA": "2026/01/02 00:00"}, {"PARAMETRO": "pH", "RESULTADO": "7"})
        self.assertEqual(year["counts"], {("350010", "network", "ecoli"): [2, 1]})
        self.assertEqual(year["months"], {("350010", "2026-03"): [1, 0], ("350010", "2026-01"): [1, 1]})
        self.assertEqual(year["dates"]["350010"], ("2026-03-05", "2026-01-02"))

    def test_low_chlorine_is_fine_with_another_disinfectant(self):
        low = {"PARAMETRO": "Cloro residual livre (mg/L)", "RESULTADO": "0,1"}
        other = {"PARAMETRO": "Cloro residual combinado (mg/L)", "RESULTADO": "2,5"}
        self.assertEqual(read(low)["counts"]["350010", "network", "chlorine"], [1, 1])
        self.assertEqual(read(low, other)["counts"]["350010", "network", "chlorine"], [1, 0])
        self.assertEqual(read(low, other | {"NU_AMOSTRA": "2"})["counts"]["350010", "network", "chlorine"], [1, 1])

    def test_trucks_need_more_chlorine_and_have_no_exemption(self):
        truck = {"TP_ABASTECIMENTO": "CARRO-PIPA", "TP_PROCEDENCIA_COLETA": "CARRO-PIPA"}
        low = truck | {"PARAMETRO": "Cloro residual livre (mg/L)", "RESULTADO": "0,4"}
        other = truck | {"PARAMETRO": "Cloro residual combinado (mg/L)", "RESULTADO": "2,5"}
        self.assertEqual(read(low, other)["counts"]["350010", "truck", "chlorine"], [1, 1])

    def test_high_chlorine_is_counted_apart(self):
        counts = read({"PARAMETRO": "Cloro residual livre (mg/L)", "RESULTADO": "5,5"})["counts"]
        self.assertEqual((counts["350010", "network", "chlorine"], counts["350010", "network", "chlorineHigh"]), ([1, 0], [1, 1]))

    def test_company_totals(self):
        names = ("Parâmetro", "Tipo da Forma de Abastecimento", "Ponto de Monitoramento", "Código IBGE", "Campo", "Valor", "Mês de referência")
        line = lambda field, value, point="SISTEMA DE DISTRIBUIÇÃO": ["Escherichia coli", "SAA", point, "350010", field, value, "3"]
        result = company(iter([{n: i for i, n in enumerate(names)}, line("Número de amostras analisadas", "10"),
                               line("N de amostras com presença para Escherichia coli", "1"), line("N de amostras com ausência para Escherichia coli", "9"),
                               line("Número de amostras analisadas", "50", "SAÍDA DO TRATAMENTO")]))
        self.assertEqual(result, {("350010", "network"): [10, 1, 1]})


class Output(unittest.TestCase):
    def test_silent_towns_stay_and_addresses_do_not(self):
        records, _ = assemble({2026: read({"RESULTADO": "PRESENTE"})}, {}, official((3500105, "Adamantina", "SP"), (2100055, "Açailândia", "MA")))
        silent = next(r for r in records if r["uf"] == "MA")
        self.assertEqual((silent["last"], silent["years"]), (None, {}))
        self.assertNotIn("fulano", json.dumps(records).lower())

    def test_unknown_code_stops(self):
        with self.assertRaises(ValueError):
            assemble({2026: read({"CO_MUNICIPIO_IBGE": "999999"})}, {}, official((3500105, "Adamantina", "SP")))


if __name__ == "__main__":
    unittest.main()
