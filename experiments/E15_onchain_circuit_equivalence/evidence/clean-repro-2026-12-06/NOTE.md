# First clean-room reproduction, 6 Dec 2026. Its automated mutation step was INVALID; the logs are kept as they are

These files are the coordinator's first clean-environment run of the pre-relicensing package. They are kept because
the run's automated mutation step was **invalid**, and that failure has to stay visible.

| File | sha256 (as shipped) | Notes |
|---|---|---|
| `e15_clean_repro.sh` | `a6adfa8c45ad14eb6f9f5df5dc106f6c173f5a97866bfe1418bd5850571055f1` | Verbatim. It makes a fresh anonymous `git clone` of the public repository at tag `r11.1`, copies the package in, runs `shasum -c`, runs `verify_public.sh` with Python 3.9 and 3.12 under `env -i`, then runs a "mutation control" |
| `e15-clean-repro.log` | `71b1d83cff3fb77b9d133d05f3fc86b6dfc2abcda2da135deeab3bc30258b776` | The log, with **one substitution**: line 19, `/Users/<user>/` → `~/` (a local home path). The original file's sha256 is `ff7eab31a37b25aba943cdc0eb5793782a8921045ffcd71282943c528be2d2b3`, kept privately by the project. No other byte differs |
| `e15-mutation-control.log` | `f4649960c7eee94abb194d685cca704473e510812d0a51825bb4fd90735ff5df` | Verbatim. The manual rerun |

## What the run showed
**What was valid:**
- The clone was at commit `31a885dc…` (r11.1).
- `SHA256SUMS`: 0 failures.
- `verify_public.sh` passed on Python 3.9 and on Python 3.12: identical bytecode, 17,670/17,670 Python, 17,670/17,670
  EVM, 400/400 memory.

**What was invalid: the automated mutation step.**
- `SOL=$(find . -name AlphaCircuit.sol | head -1)` selected `./code/out/AlphaCircuit.sol`. That is Foundry's
  build-output **directory**, created by the preceding `verify_public.sh` runs, not the source file.
- `cp` and `perl -pi` both refused to act on a directory (see the log).
- Nothing was mutated, and `verify_public.sh` then passed on the unmodified source (`mutant rc=0`).
- The step therefore tested nothing. Its "rc=0" must not be read as a result either way.

**The manual rerun** (`e15-mutation-control.log`):
- It mutated `code/src/AlphaCircuit.sol` line 150 (`<= 5` → `< 5`).
- `verify_public.sh` stopped at the bytecode-comparison stage with rc 3.
- That shows only that a **modified bytecode** is detected. It shows nothing about **behaviour**, because the vector
  stages never ran.

## Replacement
`code/scripts/mutation_control.sh` (README §8.3) replaces the invalid step:
- It selects the source by exact path and asserts that it is a regular file with the expected sha256.
- It applies 9 named mutations in different code regions, each of which must change the source hash.
- It rebuilds cleanly and requires the bytecode to change.
- Bytecode detection: it requires `verify_public.sh` to fail.
- Behaviour detection, recorded separately: it runs targeted inputs through the mutated code on the original and
  mutant contracts and on the Python reference, and re-executes all public vectors on the mutant.
- It restores the file and checks the hash, and finally requires `verify_public.sh` to pass.

The final clean-environment run of that script is in `../final-clean-run-2026-12-06/`.
