# Contributing

Use synthetic fixtures and a disposable workspace. Keep private inputs and service configuration outside this repository. Please include a regression test for changed behavior.

```sh
python3 -B -m unittest discover -s tests -v
node --check web/app.js
```

The first command uses only Python. Two upstream-specific tests are skipped unless `HYBRID_CHECKOUT` points to a trusted [pinned Hybrid checkout](docs/hybrid.md). To include them, install Node.js 24.11+ on the 24.x line and run the following command.

```sh
HYBRID_CHECKOUT="$PWD/../mayf3-hybrid-workbench" python3 -B -m unittest discover -s tests -v
```

For viewer changes, try both languages, keyboard navigation, a narrow screen, an empty catalog, a missing receiver and a newly registered project. Never publish a real catalog to reproduce a problem.
