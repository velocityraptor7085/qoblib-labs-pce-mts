# Reproduce the LABS comparison without new IBM jobs

Read [the research brief](RESEARCH-BRIEF.md) for the motivation and [the protocol](METHOD.md) for all settings. The original run used macOS arm64, Apple M5 Max, 36 GiB RAM, Python 3.15.2 and Apple clang 21.0.0. Exact dependency pins are in `requirements.txt`. Results are for the full LABS objective; PCE supplies seeds, not the final answer. No advantage or optimality proof is claimed.

## Check the evidence

In a fresh checkout, verify the checksums before running code. Use `shasum -a 256 -c SHA256SUMS` on macOS or `sha256sum -c SHA256SUMS` on Linux. Keep the data under `artifacts/`. Review source before execution. No credentials, hardware calls, prebuilt binaries, or internet access beyond installing dependencies are needed to replay the measurements.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
make test
.venv/bin/python compare_hardware.py --out replay.csv
```

`make test` compiles the search from source, tests general and paired-flip updates, and runs the Python tests using local Aer and mocks. The replay command uses saved histograms to repeat CPU decoding and MTS, checks all 495 hardware strings, and permutes the same observed correlators for the control. It compares against saved local controls. Compare `replay.csv` with `hardware-comparison.csv` as parsed CSV; exact C++ random streams can differ across standard libraries. The original hardware measurements cannot be recreated from a simulator or random seed. `batch.py` is provided to document how the jobs were compiled and submitted; **do not run its submit command for replay**.

### Evidence index

- `artifacts/local/labsNNN/00i.json`: training plan, finite-shot Aer counts and simulator, random-start and shuffled-Aer outcomes. `artifacts/classical/` contains the separate 25,000-generation campaign. `artifacts/longer/` is a timing sensitivity check, not a fourth proposed entry.
- `artifacts/ibm-pilot/` and `artifacts/ibm-rest/`: frozen parameters in `plan.json`, six job identifiers in `job-*.json`, measured Z/X/Y counts, timestamps, and finalized usage in `samples-*.json`. Entry j in a job's `counts` corresponds to entry j in its plan chunk. Per-length files hold time traces and best strings. Do not add pilot results twice.
- `hardware-comparison.csv`: per-length best and median scores and hits across the matched-generation methods. `results.csv` includes higher-budget classical search. `pilot-comparison.csv` is a subset. `exploratory-output.txt` documents earlier notebook work only.
- `reference.csv`: objective values and statuses extracted from [ZIB-AOPT/QOBLIB](https://github.com/ZIB-AOPT/QOBLIB/blob/55384509a610f040bea517a6c16079ce5c4edf0d/02-labs/solutions/README.md), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). `template.csv` is the upstream submission header at that revision.

### Optional fresh local computations

Use new output directories. The commands do not use an IBM account. The exact saved times are measurements on the original machine; do not expect to reproduce them.

```sh
.venv/bin/python run.py --scope all --workers 4 --trials 5 --generations 5000 --shots 512 --out rerun/local
.venv/bin/python classical.py --workers 4 --trials 5 --generations 25000 --out rerun/classical
.venv/bin/python time_control.py --input rerun/local --out rerun/longer
```

### Regenerate the three review directories

Use a trusted local checkout of `ZIB-AOPT/QOBLIB` at `55384509a610f040bea517a6c16079ce5c4edf0d` for validation. `QOBLIB` must point to its root. Inspect the official checker sources first. The Rust checker for this revision has no third-party dependencies. The validator checks the official CSV, file layout, and every trace's final energy against its own submitted sequence. Return code 20 from `check_labs` means a valid but suboptimal string; the methods do not claim an optimality bound.

```sh
rustc --edition 2021 -O "$QOBLIB/02-labs/check/src/bin/check_labs.rs" -o build/check_labs
.venv/bin/python prepare_submission.py --out submission-kit-replay \
  --checker "$QOBLIB/misc/ci/check_submission.py" --binary build/check_labs
```

An export without identity metadata is a local review copy. Dates and folder names change with the date of export; energies and archived timings do not. Submission responsibility and AI disclosure belong to the human submitter. No tool here opens a PR.
