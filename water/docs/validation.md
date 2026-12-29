# How the figures were checked

Files published on 18 December 2026 (2022 to 2026) and 25 March 2026 (2014 to 2021), last sample 15 December 2026. Checked on 28 and 29 December 2026 by an AI coding agent (Claude). No person has repeated the checks yet.

## Results

| Check | Result |
| --- | --- |
| Second count of every figure, with another CSV reader and the rules rewritten in SQL (`pipeline/verify.py`) | 473,553 figures from 28,132,417 results, 0 different |
| [De Olho na Água SP](https://deolhonaaguasp.com.br/), an independent panel, 645 cities, public network, 2025 and 2026 | *E. coli* and total coliforms: 1,290 of 1,290 equal |
| First check published in [discussion 17](https://github.com/orgs/Tokens4Humanity/discussions/17), 2024 | All numbers reproduced |
| Ministry API, 12 cities, 2025, record by record | 2,457 records found, all equal to the file. The API lacks 2,699 of the file's 5,156 records |
| *E. coli* present with total coliforms absent in the same sample, 2025 and 2026 | 0 of 80,504. One implies the other, so this would be an error |
| Report dated before collection, 2025 and 2026 | 0 of 6,125,488 |
| Suppliers' totals: analysed equals present plus absent, 2025 | 12 of 24,646 systems do not add up |

Turbidity and fluoride also matched the São Paulo panel in every city before we began to leave out impossible values. Now 9 and 49 of 1,290 differ for that reason. Chlorine differs by rule, explained below.

## What the checks changed

- **The API is incomplete.** For Itirapina, SP, it returns nothing for 2025 and the file has 363 records. Use the files.
- **Water inside buildings is worse than the network, by less than it seems.** In 2025 the plain shares are 6.5% and 2.2%. Within the same supply system the gap is 5.7% against 3.5%. The rest comes from which systems take samples inside buildings.
- **"Below the limit" is not always low.** Some laboratories report chlorine as "below 2.0 mg/L". That cannot show it was under 0.2, so it is left out.
- **Some values are typing errors.** Chlorine of 999 mg/L exists. Chlorine above 20 mg/L, turbidity above 1,000 uT and fluoride above 10 mg/L are left out.
- **High chlorine is not reported.** Thousands of results are exactly 5.5 mg/L, which looks like the ceiling of a meter.

## Health departments and suppliers disagree

In 2025, over the same 3,984 public supply systems with 12 or more samples on each side, health departments found *E. coli* in 1.45% of network samples and suppliers reported 0.13%. In 970 of the 1,179 systems where health departments found it, the supplier reported none.

This does not show that anyone is wrong or hiding results. The two choose different places and days. Health departments marked almost all these samples as routine, so the file does not say whether they looked for trouble.

## What the figures cannot say

- **Samples are not random.** A higher share can mean a team that looks harder. Do not rank cities.
- **One sample is one tap on one day.**
- **No sample in the file is not proof of no testing.** 96 municipalities have no *E. coli* sample of drinking water from 2014 to 2026. Suppliers reported tests in 39 of them since 2023.
- **Follow-up is a lower bound.** A second visit is matched by the written address. Another spelling looks like no visit, and suppliers' repeat samples are not published by address.
- **Recent months are incomplete.** Half of the samples took more than 22 days to appear and one in ten more than 90.
