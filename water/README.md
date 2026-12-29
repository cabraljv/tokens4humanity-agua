# Is my tap water safe?

Working title. Draft in progress, not yet reviewed.

Type a Brazilian city and see how many drinking water samples the health department took, how many had *E. coli* and when the last one was. Cities with no samples are shown as such, never as clean.

Started from an [open question by @PAMF2](https://github.com/orgs/Tokens4Humanity/discussions/17).

## Build the figures

Python 3.11 or later, no packages. About 600 MB of downloads.

```sh
python pipeline/fetch.py 2024 2025 2026
python pipeline/build.py 2024 2025 2026
python -m unittest discover -s tests
```

The result is `data/out/water.json`, with one record per municipality in the IBGE list.

## Rules

- **Only water people drink.** Samples from rivers, wells before treatment and treatment plants are left out. *E. coli* there is expected or not yet a risk to anyone.
- **Kinds of supply stay apart.** Public network, inside the building after its tank, shared well, private well and water truck have very different results. A single average would mislead.
- **No addresses or names.** The source files hold street addresses and names of residents. Nothing below municipality level is written.
- **No ranking of cities.** Health teams choose where to sample, so a higher share can mean a team that looks harder.

## Source

[Sisagua, basic parameters of health surveillance](https://dadosabertos.saude.gov.br/dataset/sisagua-vigilancia-parametros-basicos), Ministry of Health, CC BY. Results usually appear weeks after the sample: half took more than 22 days and one in ten more than 90, so recent months are incomplete.
