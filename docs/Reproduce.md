# Running the checks

From the repository root, activate a Python 3.11 virtual environment and install the development packages.

```sh
python -m pip install -r requirements-dev.txt
python -m pytest -q -rs
python -m tools.replay_case
```

The last command generates two reports under `local/replay/`. Compare them with the [published examples](../reports/README.md). The tests check both files, the evidence links, the saved model scores and the experiment summaries. One optional test needs the two related projects. On Windows, `python tools/browser_check.py` uses Edge and a temporary database. It writes captures to `local/screenshots/`.

The optional integration test reads the latest validation run and the demo under `../windows-threat-hunting/reports/runs` and the matching `../automated-threat-intelligence/reports/project1.enriched_alerts.json`. Set `PROJECT1_RUNS` if the Windows runs are elsewhere.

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

The last command compares the same number of top-ranked windows on previously unseen sources. It does not change the thresholds. Compare the output with [budget.json](../results/v12/budget.json).

[Baseline protocol](protocol.md) · [v1.1 protocol](protocol-v11.md) · [v1.2 protocol](protocol-v12.md) · [Results](../reports/benchmark.md)
