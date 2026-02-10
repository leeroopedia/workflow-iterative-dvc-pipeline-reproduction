# DVC Pipeline Reproduction

> Reproduce DVC pipelines by executing stages in dependency order, skipping unchanged stages, and caching results for future reuse.

## Overview

### What is this?

DVC (Data Version Control) pipelines define multi-step data processing and ML training workflows as a directed acyclic graph (DAG) of stages. Each stage has a command, input dependencies, and output artifacts. Pipeline reproduction determines which stages are outdated and runs only what is necessary, in the correct order.

This repository provides a clean, educational implementation of DVC's pipeline reproduction workflow -- the system behind `dvc repro`.

### Why use this?

Without pipeline reproduction, you would need to manually track which files have changed, figure out which processing steps need to re-run, execute them in the right order, and record what was produced. This is error-prone, especially as pipelines grow. DVC's reproduction engine automates all of this through content-hash-based change detection and graph-based execution planning.

### When to use this?

This workflow is the right choice when:

- You have modified source code, parameters, or input data and need to regenerate downstream outputs
- You want to verify that a pipeline is fully reproducible from its current inputs
- You are setting up CI/CD that must rebuild ML artifacts on changes
- You want to selectively re-run parts of a pipeline using target stages

**Example use cases:**

- Re-training an ML model after updating the training script or hyperparameters
- Regenerating features after modifying the preprocessing logic
- Running only the evaluation stage and its dependencies after fixing a bug
- Verifying reproducibility of a full pipeline in a clean environment

---

## Quick Start

### Prerequisites

- Python 3.10+
- `networkx`, `pyyaml`, `funcy` (installed via requirements.txt)

### Installation

```bash
git clone https://github.com/leeroopedia/workflow-iterative-dvc-pipeline-reproduction.git
cd workflow-iterative-dvc-pipeline-reproduction
pip install -r requirements.txt
```

### Basic Usage

```bash
# Reproduce all stages in the pipeline
python scripts/reproduce.py

# Reproduce specific stages (and their dependencies)
python scripts/reproduce.py train evaluate

# Preview execution plan without running anything
python scripts/reproduce.py --dry

# Force re-execution of all stages
python scripts/reproduce.py --force

# Inspect pipeline structure
python scripts/inspect_pipeline.py --graph
```

---

## Project Structure

```
workflow-iterative-dvc-pipeline-reproduction/
├── README.md
├── requirements.txt
├── setup.py
├── config/
│   └── default.yaml              # Default reproduction settings
├── src/
│   ├── __init__.py
│   ├── reproduce.py               # Main orchestration engine (Steps 1-6)
│   ├── parsing/
│   │   ├── __init__.py
│   │   ├── resolver.py            # Step 1: Pipeline definition loading & variable resolution
│   │   └── interpolate.py         # ${var} interpolation engine
│   ├── graph/
│   │   ├── __init__.py
│   │   ├── builder.py             # Step 2: DAG construction and validation
│   │   └── traversal.py           # Step 3: Execution order planning (DFS post-order)
│   ├── stages/
│   │   ├── __init__.py
│   │   ├── stage.py               # Stage and PipelineStage data classes
│   │   ├── loader.py              # Stage loading from dvc.yaml definitions
│   │   ├── freshness.py           # Step 4: Content-hash change detection
│   │   └── runner.py              # Step 5: Subprocess command execution
│   ├── lockfile/
│   │   ├── __init__.py
│   │   ├── reader.py              # Lockfile parsing (dvc.lock)
│   │   ├── serialize.py           # Step 6: Stage state serialization
│   │   └── writer.py              # Lockfile writing and updating
│   └── utils/
│       ├── __init__.py
│       └── errors.py              # Error handling strategies (fail/keep-going/ignore)
├── scripts/
│   ├── reproduce.py               # CLI entry point for reproduction
│   └── inspect_pipeline.py        # CLI for pipeline inspection
├── examples/
│   ├── dvc.yaml                   # Example ML pipeline definition
│   └── params.yaml                # Example parameter file
└── tests/
    ├── __init__.py
    ├── test_interpolation.py      # Variable interpolation tests
    ├── test_graph.py              # Graph construction and traversal tests
    └── test_stages.py             # Stage loading and freshness tests
```

**Why this structure?** The code is organized by the six steps of the reproduction workflow. Each subdirectory under `src/` maps to a distinct concern: parsing pipeline definitions, building the dependency graph, managing stages (loading, checking, executing), and handling lockfiles. This mirrors DVC's own internal architecture and makes it straightforward to trace the flow from `dvc.yaml` through graph traversal to stage execution.

---

## Configuration

### Key Parameters

| Parameter | CLI Flag | Description | Default |
|-----------|----------|-------------|---------|
| `targets` | positional | Specific stages to reproduce | All stages |
| `force` | `-f` / `--force` | Force re-execution, bypass freshness checks | `false` |
| `dry` | `--dry` | Preview plan without executing | `false` |
| `single_item` | `-s` / `--single-item` | Run only the named stage (no graph traversal) | `false` |
| `pipeline` | `-p` / `--pipeline` | Include entire pipeline containing targets | `false` |
| `downstream` | `--downstream` | Include stages downstream of targets | `false` |
| `force_downstream` | `--force-downstream` | Force re-execution of all downstream stages | `false` |
| `allow_missing` | `--allow-missing` | Don't treat missing outputs as changes | `false` |
| `on_error` | `-k` / `--ignore-errors` | Error handling: fail, keep-going, or ignore | `fail` |

---

## Detailed Usage

### The Six-Step Reproduction Workflow

#### Step 1: Load Pipeline Definition

Reads `dvc.yaml` and resolves variable interpolations from `params.yaml`. Supports `${var}` syntax, `foreach` constructs (iterate over lists/dicts), and `matrix` constructs (cartesian product expansion).

```yaml
# dvc.yaml with variable interpolation
stages:
  train:
    cmd: python train.py --lr=${train.lr} --epochs=${train.epochs}
    deps:
      - train.py
      - data/features.csv
    params:
      - train.lr
      - train.epochs
    outs:
      - model/model.pkl
```

#### Step 2: Build Dependency Graph

Constructs a directed acyclic graph where stages are nodes and edges represent data dependencies. Validates for cycles and overlapping outputs.

```bash
# Visualize the graph
python scripts/inspect_pipeline.py --graph
```

#### Step 3: Plan Execution Order

Uses DFS post-order traversal to determine the correct execution sequence. Dependencies always execute before their dependents.

```bash
# Preview the execution plan
python scripts/reproduce.py --dry

# Plan for specific targets
python scripts/inspect_pipeline.py --plan train
```

#### Step 4: Check Stage Freshness

Compares current content hashes of dependencies and outputs against values in `dvc.lock`. A stage is stale if any dependency changed, any output is missing, or the stage definition was modified.

```bash
# Check which stages are stale
python scripts/inspect_pipeline.py --freshness
```

#### Step 5: Execute Stages

Runs stale stage commands via subprocess with proper shell setup, signal handling, and environment variables (`DVC_ROOT`, `DVC_STAGE`).

#### Step 6: Update Lockfile

Writes updated content hashes to `dvc.lock` for all executed stages, preserving entries for stages that were not re-run.

### Error Handling Modes

```bash
# Stop on first failure (default)
python scripts/reproduce.py

# Skip dependents of failed stages, continue independent branches
python scripts/reproduce.py --keep-going

# Continue all execution regardless of failures
python scripts/reproduce.py --ignore-errors
```

### Scope Control

```bash
# Reproduce only the train stage and its dependencies
python scripts/reproduce.py train

# Reproduce the full pipeline containing the train stage
python scripts/reproduce.py --pipeline train

# Reproduce train and everything downstream of it
python scripts/reproduce.py --downstream train

# Force downstream stages to re-run after any change
python scripts/reproduce.py --force-downstream
```

---

## Development

### Running Tests

```bash
python tests/test_interpolation.py
python tests/test_graph.py
python tests/test_stages.py
```

Or with pytest:

```bash
pip install pytest
pytest tests/
```

---

## References

- [DVC Repository (Iterative)](https://github.com/iterative/dvc) -- the source implementation this workflow is derived from
- [DVC Documentation](https://dvc.org/doc) -- official DVC documentation
- [dvc repro Command Reference](https://dvc.org/doc/command-reference/repro) -- detailed CLI reference for pipeline reproduction

---

## License

MIT
