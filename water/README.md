# Is my tap water safe?

A data pipeline, in draft. It turns the Ministry of Health's drinking water samples into figures for each of Brazil's 5,571 municipalities, from 2014 to 2026. There is no page yet.

It started from an [open question by PAMF2](https://github.com/orgs/Tokens4Humanity/discussions/17). For a city view, see [Eduardo Ferraz's pull request to Geowatch](https://github.com/Tokens4Humanity/geowatch/pull/64), which shows the last test, failed samples and later tests. This work adds the years before 2025, chlorine, turbidity, fluoride and coliforms, five kinds of supply, and the suppliers' own results next to those of the health departments.

[How the figures were checked, and what they cannot say](docs/validation.md).

## Build the figures

Python 3.11 or later, no packages. About 2.3 GB of downloads and a few minutes.

```sh
python pipeline/fetch.py 2014 2026
python pipeline/build.py 2014 2026
python -m unittest discover -s tests
pip install duckdb
python pipeline/verify.py
python pipeline/findings.py
```

## Output

`data/out/index.json` has the national figures, one row per municipality and the source files used. Its `columns` field names the values in each list.

`data/out/uf/` has one file per state. Each municipality has:

| Field | Content |
| --- | --- |
| `id`, `name`, `uf` | IBGE code, name and state |
| `last`, `lastBad` | Day of the last *E. coli* sample, and of the last one with the bacterium |
| `years` | By year and parameter, one `[samples, failed]` pair per kind of supply, in the order of `groups` in `index.json` |
| `months` | *E. coli* by month, all supplies, `[samples, failed]` |
| `company` | *E. coli* reported by suppliers since 2023, `[samples, failed, months reported]` |

## Rules

- **Only delivered water.** Samples from intakes and treatment, up to the outlet of the treatment, are left out.
- **Kinds of supply stay apart.** Public network, inside the building, shared well or similar, private well or similar, and water truck have very different results. A single average would mislead.
- **Two sources, never mixed.** Health departments and suppliers are shown side by side.
- **No addresses or names.** The source files hold street addresses and names of residents. Nothing below municipality level is written.
- **No ranking of cities.** Health teams choose where to sample.

Limits come from [Portaria GM/MS 888/2021](https://bvsms.saude.gov.br/bvs/saudelegis/gm/2021/prt0888_24_05_2021_rep.html): no *E. coli*, free chlorine from 0.2 to 5 mg/L (from 0.5 in water trucks), turbidity up to 5 uT and fluoride up to 1.5 mg/L. Low free chlorine is accepted when the same sample has enough combined chlorine or chlorine dioxide. A single sample with total coliforms does not break the standard, so it is counted as a presence.

## Sources

- [Sisagua, samples by health departments](https://dadosabertos.saude.gov.br/dataset/sisagua-vigilancia-parametros-basicos) and [results reported by suppliers](https://dadosabertos.saude.gov.br/dataset/sisagua-controle-mensal-parametros-basicos), Ministry of Health. The catalog entry says CC BY and the site footer says CC BY-ND 3.0. Only counts are published here.
- [IBGE list of municipalities](https://servicodados.ibge.gov.br/api/docs/localidades).
