# Frozen outcomes and selected exploratory contrasts

All differences are arm minus comparator. Display in percentage points (pp), rounded once from the archived proportion scale. Below, “Unresolved” means the interval crosses or touches the margin; “Ruled out” means the upper endpoint is below it. An improvement/non-inferiority rule is met only if the lower endpoint exceeds the margin. See [the report](TECHNICAL-REPORT.md) for estimands and [the exact-scale table](evidence/effects.csv) for unrounded entries. Study 01 exploratory contrasts are in its pinned [analysis](evidence/01/analysis.json).

## Frozen tests

### SHIFT-X 01

**Verdicts:** Unsupported.

| Group | Condition / metric | Arm − comparator | Estimate | Adjusted interval | Margin | Result |
|---|---|---|---:|---:|---:|---|
| aligned | `perception` / `early` | `cross` − `augment` | +0.91 | [+0.35, +1.52] | +3.00 | Ruled out |
| aligned | `perception` / `early_minus_pre` | `cross` − `augment` | +0.95 | [+0.39, +1.56] | +3.00 | Ruled out |
| aligned | `reward` / `early` | `cross` − `augment` | -0.04 | [-0.22, +0.00] | -3.00 | Met |
| aligned | `reward` / `mid` | `cross` − `augment` | -0.11 | [-0.30, +0.07] | -3.00 | Met |
| aligned | `dynamics` / `early` | `cross` − `augment` | +4.90 | [+3.21, +6.64] | -3.00 | Met |
| aligned | `dynamics` / `mid` | `cross` − `augment` | +8.46 | [+6.29, +10.61] | -3.00 | Met |
| aligned | `perception` / `early` | `cross` − `moment16` | -6.90 | [-9.07, -4.82] | +3.00 | Ruled out |
| aligned | `perception` / `early_minus_pre` | `cross` − `moment16` | -8.72 | [-11.11, -6.42] | +3.00 | Ruled out |
| aligned | `reward` / `early` | `cross` − `moment16` | -48.65 | [-52.00, -45.23] | -3.00 | Ruled out |
| aligned | `reward` / `mid` | `cross` − `moment16` | +0.17 | [-1.19, +1.45] | -3.00 | Met |
| aligned | `dynamics` / `early` | `cross` − `moment16` | -58.38 | [-61.52, -55.28] | -3.00 | Ruled out |
| aligned | `dynamics` / `mid` | `cross` − `moment16` | -19.86 | [-22.40, -17.30] | -3.00 | Ruled out |

### SHIFT-X 02

**Verdicts:** aligned: Unsupported; temporal: Unsupported; selective: Inconclusive; probabilistic: Unsupported; generalization: Supported.

| Group | Condition / metric | Arm − comparator | Estimate | Adjusted interval | Margin | Result |
|---|---|---|---:|---:|---:|---|
| aligned | `observation` / `frozen_reward` | `R2-*` − `R0-*` | +0.0029 | [-0.0142, +0.0213] | +1.50 | Ruled out |
| temporal | `stable` / `frozen_routing` | `R3-*` − `R0-*` | -0.0004 | [-0.0019, +0.0000] | +0.80 | Ruled out |
| temporal | `observation` / `frozen_routing` | `R3-*` − `R0-*` | -0.0023 | [-0.0139, +0.0067] | +1.20 | Ruled out |
| selective | `partial` / `unchanged_early` | `R0-A2` − `R0-A1` | +2.38 | [+1.05, +4.00] | +2.50 | Unresolved |
| selective | `partial` / `changed_mid` | `R0-A2` − `R0-A1` | +7.08 | [+4.98, +9.15] | -2.50 | Met |
| probabilistic | `drift` / `mid_reward` | `R0-A3` − `R0-A4` | -1.47 | [-1.91, -1.03] | +1.50 | Ruled out |
| probabilistic | `transition` / `mid_reward` | `R0-A3` − `R0-A4` | +11.96 | [+10.86, +13.07] | -2.50 | Met |
| generalization | `novel_joint` / `mid_reward` | `R0-A3` − `R0-A4` | +5.24 | [+4.26, +6.25] | +1.50 | Met |
| generalization | `novel_joint` / `mid_reward` | `R0-A3` − `R0-A2` | +7.56 | [+6.48, +8.66] | -2.50 | Met |

### SHIFT-X 03

**Verdicts:** persistence: Unsupported; causal_reuse: Supported; robustness: Supported; timescales: Unsupported; generalization: Unsupported.

| Group | Condition / metric | Arm − comparator | Estimate | Adjusted interval | Margin | Result |
|---|---|---|---:|---:|---:|---|
| persistence | `exact` / `early_reward` | `bank` − `a3_exact` | +4.04 | [+2.78, +5.41] | +1.50 | Met |
| persistence | `exact` / `early_reward` | `bank` − `ema_tuned` | +3.52 | [+2.00, +5.16] | +1.50 | Met |
| persistence | `exact` / `early_reward` | `bank` − `multi` | -1.91 | [-3.92, +0.08] | +1.50 | Ruled out |
| causal_reuse | `exact` / `early_reward` | `bank_sham` − `bank_erase` | +3.78 | [+2.56, +5.08] | +1.20 | Met |
| robustness | `abrupt` / `mid_reward` | `bank` − `a3_exact` | -1.44 | [-1.92, -1.00] | -2.50 | Met |
| robustness | `stable` / `reward` | `bank` − `ema_tuned` | +1.43 | [+1.22, +1.64] | -2.20 | Met |
| robustness | `drift` / `mid_reward` | `bank` − `ema_tuned` | +0.19 | [-0.19, +0.54] | -2.50 | Met |
| robustness | `false_familiar` / `early_reward` | `bank` − `a3_exact` | -0.71 | [-1.16, -0.34] | -2.50 | Met |
| timescales | `drift` / `mid_reward` | `multi` − `ema_tuned` | +0.41 | [-0.17, +0.99] | +1.20 | Ruled out |
| timescales | `abrupt` / `mid_reward` | `multi` − `a3_exact` | -19.47 | [-21.55, -17.51] | -2.50 | Ruled out |
| generalization | `withheld` / `early_reward` | `bank` − `a3_exact` | -0.22 | [-0.53, +0.06] | +1.50 | Ruled out |
| generalization | `withheld` / `early_reward` | `bank` − `ema_tuned` | -0.30 | [-0.78, +0.18] | +1.50 | Ruled out |

### SHIFT-X 04

**Verdicts:** cumulative: Unsupported; arbitration: Unsupported; robustness: Inconclusive; recurrence: Unsupported; generalization: Unsupported; memory: Unsupported.

| Group | Condition / metric | Arm − comparator | Estimate | Adjusted interval | Margin | Result |
|---|---|---|---:|---:|---:|---|
| cumulative | `mixed` / `reward` | `gate` − `a3_exact` | -0.15 | [-0.30, +0.02] | +1.00 | Ruled out |
| arbitration | `mixed` / `reward` | `share_matched` − `fixed` | -0.04 | [-0.14, +0.06] | +0.40 | Ruled out |
| arbitration | `abrupt` / `mid_reward` | `gate` − `share_matched` | +1.52 | [+1.15, +1.92] | +0.60 | Met |
| arbitration | `exact` / `early_reward` | `gate` − `share_matched` | -0.37 | [-0.79, -0.02] | -1.50 | Met |
| robustness | `abrupt` / `mid_reward` | `gate` − `a3_exact` | -2.74 | [-3.34, -2.17] | -2.20 | Unresolved |
| robustness | `false_familiar` / `early_reward` | `gate` − `a3_exact` | -1.45 | [-2.06, -0.87] | -2.00 | Unresolved |
| robustness | `stable` / `reward` | `gate` − `ema_tuned` | +2.39 | [+2.20, +2.59] | -2.00 | Met |
| robustness | `drift` / `mid_reward` | `gate` − `ema_tuned` | +0.50 | [+0.18, +0.83] | -2.00 | Met |
| recurrence | `exact` / `early_reward` | `gate` − `a3_exact` | +1.38 | [+0.70, +2.04] | +1.50 | Unresolved |
| recurrence | `exact` / `early_reward` | `gate` − `multi` | -3.59 | [-4.74, -2.40] | -1.50 | Ruled out |
| generalization | `held_recur` / `reward` | `gate` − `a3_exact` | -0.43 | [-0.57, -0.29] | +0.50 | Ruled out |
| generalization | `held_novel` / `reward` | `gate` − `a3_exact` | -0.14 | [-0.23, -0.05] | +0.50 | Ruled out |
| memory | `mixed` / `reward` | `gate_memory` − `gate` | -0.11 | [-0.17, -0.04] | +0.50 | Ruled out |
| memory | `exact` / `early_reward` | `gate_memory` − `gate` | +3.43 | [+2.51, +4.40] | +1.00 | Met |
| memory | `exact` / `early_reward` | `memory_sham` − `memory_erase` | +3.30 | [+2.41, +4.25] | +1.00 | Met |
| memory | `false_familiar` / `early_reward` | `gate_memory` − `gate` | -0.45 | [-0.67, -0.28] | -1.20 | Met |

## Exploratory content perturbation (SHIFT-X 04)

Arm = `memory_sham`, comparator = `memory_content`. Early expected reward through opportunity 48, equal block weights, pointwise 95% paired intervals, not a promotion criterion or a memory-disabled comparison. All six archived scenarios are shown.

| Condition | Difference (pp) | Pointwise interval (pp) |
|---|---:|---:|
| `exact` | +5.39 | [+4.57, +6.22] |
| `approximate` | +2.93 | [+2.41, +3.46] |
| `partial` | +4.00 | [+3.33, +4.69] |
| `pressure` | +0.27 | [-0.47, +0.98] |
| `false_familiar` | -4.59 | [-5.31, -3.88] |
| `novel` | -0.02 | [-0.78, +0.72] |

All 54 archived non-primary contrasts for 02–04 are in [the exact-scale CSV](evidence/effects.csv). The 144 separately archived SHIFT-X 01 exploratory contrasts are in [their own exact-scale table](evidence/01/exploratory.csv).
