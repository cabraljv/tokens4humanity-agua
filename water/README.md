# Is my tap water safe?

Working title. Draft in progress.

Type a Brazilian city and see how many drinking water samples the health department took, how many had *E. coli* and when the last one was. Cities with no samples are shown as such, never as clean.

Started from an [open question by PAMF2](https://github.com/orgs/Tokens4Humanity/discussions/17). [How the figures were checked](docs/validation.md).

## Build the figures

Python 3.11 or later, no packages. About 2.3 GB of downloads and a few minutes.

```sh
python pipeline/fetch.py 2014 2026
python pipeline/build.py 2014 2026
python -m unittest discover -s tests
pip install duckdb && python pipeline/verify.py
```

`data/out/index.json` has the national figures and one short row per municipality. `data/out/uf/` has the details by state: five parameters by year and kind of supply, *E. coli* by month, suppliers' own totals since 2023, and what happened after each failed sample.

## Rules

- **Only water people drink.** Samples from rivers, intakes and treatment plants are left out.
- **Kinds of supply stay apart.** Public network, inside the building, shared well or similar, private well or similar, and water truck have very different results. A single average would mislead.
- **Two sources, never mixed.** Health departments and suppliers are shown side by side.
- **No addresses or names.** The source files hold street addresses and names of residents. Nothing below municipality level is written.
- **No ranking of cities.** Health teams choose where to sample.

Limits come from [Portaria GM/MS 888/2021](https://bvsms.saude.gov.br/bvs/saudelegis/gm/2021/prt0888_24_05_2021_rep.html): no *E. coli*, free chlorine of at least 0.2 mg/L unless another disinfectant is present, turbidity up to 5 uT and fluoride up to 1.5 mg/L. A single sample with total coliforms does not break the standard, so it is counted as a presence.

## Source

[Sisagua, Ministry of Health](https://dadosabertos.saude.gov.br/dataset/sisagua-vigilancia-parametros-basicos), CC BY.
