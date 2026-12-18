# Display precision and archival note

**Scope.** This note fixes a prose display discrepancy in the consolidated publication, not an analysis or an archived study. The original SHIFT-X 04 technical report and study summary are unchanged.

**Source.** SHIFT-X 04 `results/confirm-analysis.json`, `primary.cumulative[0]`, SHA-256 `b4ac65672fe60138350e07466ea11ea9c0b4c7897469e6350a11c9f499d3d66b`. The exact row matches the archived `verification.json` entry for `cumulative / mixed / reward / gate − a3_exact`. Values are expected reward per opportunity on the original 0–1 scale; multiply by 100 to display percentage points. Round once, to nearest, from the exact archive.

| Field | Exact archived fraction | Before final display (pp) | Two decimals (pp) |
|---|---:|---:|---:|
| Point estimate | `-0.0014527168657098497` | −0.14527168657098497 | −0.15 |
| Lower endpoint | `-0.0030152946976678714` | −0.30152946976678714 | −0.30 |
| Upper endpoint | `0.00015268136880227965` | +0.015268136880227965 | **+0.02** |

The archived study summary says **+0.01 pp**; that does not match nearest-hundredth rounding of the archived endpoint. The original technical report's **+0.02 pp** is correct. The origin of the summary's display difference is not established by the archive. No interval, decision rule or scientific verdict changed: the interval crosses zero and its upper bound remains below the +1.00 pp margin. Public copy and figures should use **−0.15 pp [−0.30, +0.02]**.

## Exact SHIFT-X 04 content estimates

`exploratory` rows with `metric=early_reward`, `arm=memory_sham`, `comparator=memory_content`. Fractions below are the original JSON decimals, not rounded plot inputs. Pointwise paired 95% bootstrap intervals are exploratory; they are not the adjusted intervals used in the frozen memory family.

| Scenario | Estimate | Lower | Upper | Display (pp) |
|---|---:|---:|---:|---|
| `exact` | `0.053899351840040514` | `0.04574537245456928` | `0.062179669842589644` | +5.39 [+4.57, +6.22] |
| `false_familiar` | `-0.04586254046963794` | `-0.05312222100661269` | `-0.03881611198719059` | −4.59 [−5.31, −3.88] |
