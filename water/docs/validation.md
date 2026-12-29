# How the figures were checked

Checked on 28 and 29 December 2026 by an AI coding agent, Claude Code. A second agent then reviewed the work and found mistakes, listed below. No person has repeated the checks yet.

The last *E. coli* sample of delivered water in the files is from 15 December 2026. `data/out/index.json` records the date and SHA-256 of every source file, because the ministry replaces them.

## Results

| Check | Result | Repeat it |
| --- | --- | --- |
| Second count, with another CSV reader and the rules rewritten in SQL | 1,125,974 figures from 27,216,975 results, 0 different | `pipeline/verify.py` |
| [De Olho na Água SP](https://deolhonaaguasp.com.br/), 645 cities, public network, 2025 and 2026 | *E. coli* and total coliforms: 1,290 of 1,290 equal | By hand, on its city pages |
| Ministry API, 12 cities, 2025, record by record | 2,457 records found, all equal to the file. The API lacks 2,699 of the file's 5,156 records | One-off script, not kept |
| *E. coli* present with total coliforms absent in the same sample, 2025 and 2026 | 0 of 80,504. One implies the other, so this would be an error | `pipeline/findings.py` |

These checks show that the files were counted correctly. The São Paulo panel reads the same files, and the second count applies the same rules, so neither shows that the data or the rules are right.

The 12 cities of the API check are Barroquinha, Belo Campo, Cruzília, Itacurubi, Itirapina, Medicilândia, Milton Brandão, Pitimbu, Poção, Rio Paranaíba, São Martinho (SC) and Vila Nova do Sul.

## Mistakes found and fixed

- **Water still at the treatment was counted as delivered.** In shared supplies, the first version kept samples taken before disinfection and at the outlet of the treatment. Without them, the 2025 share with *E. coli* goes from 16.3% to 18.2%.
- **Trucks had the wrong limit.** They must carry at least 0.5 mg/L of free chlorine, not 0.2.
- **Chlorine above 5 mg/L was not reported.** It now has its own count, `chlorineHigh`.
- **The second count covered only part of the output.** It now covers samples, months, dates, names, national totals and suppliers. It found one more mistake, in the number of months reported by one supplier.
- **A follow-up figure was removed.** It undercounted repeat failures and had no comparison with clean samples. [Eduardo Ferraz's analysis](https://github.com/orgs/Tokens4Humanity/discussions/17#discussioncomment-20868513) answers that question better.

## Choices that change the figures

- **"Below the limit" is not always low.** Some laboratories report chlorine as "below 2.0 mg/L". That cannot show it was under 0.2, so it is left out. The same applies to turbidity and fluoride. This and the next rule explain why 9 turbidity and 49 fluoride figures of 1,290 differ from the São Paulo panel.
- **Some values are typing errors.** Chlorine of 999 mg/L exists. Chlorine above 20 mg/L, turbidity above 1,000 uT and fluoride above 10 mg/L are left out.
- **Many high chlorine results are exactly 5.5 mg/L.** This may be the ceiling of a meter. They still count as above 5.
- **Some collection points are blank.** This is true of 94% of the samples taken from private supplies outside a building, and 69% of those from shared ones, in 2025. Some may be raw well water. People drink from untreated wells, so these samples stay.

## What stands out

All from `pipeline/findings.py`.

- **Health departments and suppliers disagree.** In 2025, over the same 3,984 public supply systems with 12 or more samples on each side, health departments found *E. coli* in 1.45% of network samples and suppliers reported 0.13%. In 970 of the 1,179 systems where health departments found it, the supplier reported none.
- **Water inside buildings is worse than in the network.** In 2025 it was 5.7% against 3.5%, over the 856 public systems with 5 or more samples in each, weighted by the samples inside buildings. The plain shares, 6.5% and 2.2%, overstate the gap.

Neither shows a cause. Health departments and suppliers choose different places and days, and health departments marked almost all these samples as routine, so the file does not say whether they looked for trouble.

## What the figures cannot say

- **Samples are not random.** A higher share can mean a team that looks harder. Do not rank cities.
- **One sample is one tap on one day.**
- **No sample in the file is not proof of no testing.** 96 municipalities have no *E. coli* sample of delivered water from 2014 to 2026. Suppliers reported tests in 39 of them since 2023.
- **Recent months are incomplete.** Half of the 2025 samples took more than 22 days to appear and one in ten more than 92.

## What would change our mind

- If suppliers and health departments sampled the same taps in the same week and still disagreed, the difference would not come from where they look.
- If health departments chose places because of complaints or past failures, their higher share would say little about the network as a whole.
