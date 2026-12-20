# Running the tests

From the repository root, activate a Python 3.11 virtual environment and install the development packages.

```sh
python -m pip install -r requirements-dev.txt
python -m pytest -q -rs
python -m tools.replay_case
```

The replay writes two reports to `local/replay/`. The [export test](../tests/test_reports.py) compares them with the [published examples](../reports/README.md). Only the three-event version should mention the one-second interval. Other tests check evidence links, model scores and experiment totals.

On Windows, run `python tools/browser_check.py` to test the interface and downloads in Edge. It uses a temporary database and writes screenshots to `local/screenshots/`.

## Testing imports from the other projects

The [integration test](../tests/test_cases.py) skips when these local files are missing.

| Input | Default location |
|---|---|
| Sample run | `../windows-threat-hunting/reports/runs/portfolio-release-demo/` |
| Validation cases | Latest `validation-*` directory under the same `runs/` folder |
| IOC assessments | `../automated-threat-intelligence/reports/project1.enriched_alerts.json` |

Set `PROJECT1_RUNS` to the directory containing both Windows runs if you keep them elsewhere.

## Rebuilding the models

The dashboard already includes the fitted models. To repeat training, use a separate copy of the repository, a C++14 compiler named `g++`, `curl` and about 20 GB of free space. These commands replace the model and result files in that copy.

The [preparation script](../tools/prepare.py) fetches the authentication logs and Red Team labels from a [fixed snapshot](https://huggingface.co/datasets/Taqui/lanl-cyber-datasets/tree/26b44e74f7ee7fd76acd37c1bef97064a423c977/lanl-2015) and checks both SHA-256 digests. See [LANL](https://csr.lanl.gov/data/cyber1/) for field definitions. Keep the intermediate files in `local/` between steps.

### 1. Rule and Isolation Forest baseline

```sh
python tools/prepare.py
python -m experiments.train
python -m experiments.verify
```

### 2. Account and machine history

```sh
python tools/build_history.py
python -m experiments.train_v11
python -m experiments.verify_v11
```

### 3. Session coverage and held-out machines

```sh
python tools/build_history.py --v12
python -m experiments.train_v12
python -m experiments.folds_v12
python -m experiments.evaluate_v12
python -m experiments.verify_v12
python -m experiments.budget_v12
```

The last command ranks windows from previously unseen sources across all 18 test days and writes [budget.json](../results/v12/budget.json). Check `review.1000.sessions` for each version. Both values should be zero. This comparison uses the top 1,000 windows for the whole period, independently of the daily review limit.

[Baseline protocol](protocol.md) · [v1.1 protocol](protocol-v11.md) · [v1.2 protocol](protocol-v12.md) · [Results](../reports/benchmark.md)
