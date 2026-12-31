# agent-controller

Rules and evidence checks for AI agents that work through GitHub.

An existing tool, currently [T3 Code](https://github.com/pingdotgg/t3code), runs the AI workers. Agent Controller holds the rules they follow and decides from GitHub state, CI and independent review, not from provider self-reporting, whether a pull request's exact head passed. See [`docs/NORTH_STAR.md`](docs/NORTH_STAR.md).

## Status

This project is under active development. Repository visibility, release, and deployment remain human-controlled. Workers may mark a PR Ready and merge it only under the conditions in [rules §2](docs/governance/rules.md).

The repository is currently undergoing a public-readiness audit. See [`docs/PUBLIC_REPOSITORY_READINESS.md`](docs/PUBLIC_REPOSITORY_READINESS.md) for the publication gate and evidence requirements.

## Validation

Draft PRを1操作ずつ進める入口は [`advance-pr` 操作手順](docs/operations/advance-pr.md) を参照してください。CI・独立レビュー・修正要求を既存機能で進め、Ready/mergeの手前で止まり、続きは [規則§2](docs/governance/rules.md) の条件に従います。

The deterministic test suite uses Python 3.12. Install the pinned runtime/test dependencies first:

```text
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```

The workflow-aware private-CI authority checks use the pinned PyYAML dependency from `requirements.txt`; owner-machine Phase 0/5 tooling must use the same dependency set.

The Windows junction containment regression is also run separately in GitHub Actions on `windows-latest`.

## Trust boundary

Provider completion text, generated artifacts, GitHub publication, CI, independent review, Controller classification, and human approval are distinct facts. A provider saying that work is complete is not by itself authority to merge, release, deploy, or perform another human-final effect.

Do not place credentials, private keys, or unnecessary machine-specific identifiers in public-facing Issues, PRs, logs, or durable evidence. New public-facing infrastructure evidence should use normalized placeholders unless an exact value is materially required for verification.

## License

This project is licensed under the MIT License. See [`LICENSE`](LICENSE).
