# halden-kit

Companion lab code for **AI for Data Governance and Data Quality** by Rajesh Ranjan Mahapatra (subtitle: *AI-Ready Data: Lineage, Definitions and Stewardship the Agents Can Trust*).

This repository is the code the book's **Lab** and **Try It Yourself** boxes, and the exercises that call the kit, tell you to run. It is not the book itself, and it does not include the book's text, figures, or publication build tools.

Everything here runs against **synthetic fixtures** for two fictional companies: **Halden Manufacturing** (26 plants, 40 ERP instances, a warehouse, a BI copilot) and **Copperfield Dairy** (one ERP, one analyst). No real company, client or personal data is included.

## Install

Python 3.10 or later is required. GNU make is optional.

```bash
python3 -m venv .venv-kit
.venv-kit/bin/pip install -r requirements.txt
.venv-kit/bin/pip install -e ".[dev]"
```

Or: `make setup`.

## Tests

```bash
.venv-kit/bin/python -m pytest
```

Or: `make test`. The tests rebuild the fixtures in a temporary directory; they do not need anything in `data/`.

## How to run a chapter lab

Most chapters say to start with `make chNN`, which is the same as:

```bash
.venv-kit/bin/python -m haldenkit chNN --workdir data
```

The kit writes reports and registers into `data/` (gitignored). Failure injections used in the Try It Yourself steps are passed with `--inject` (or, for Chapter 1, `--inject-consignment`).

Example, Chapter 1:

```bash
make ch01
.venv-kit/bin/python -m haldenkit ch01 --workdir data --inject-consignment P24
```

## Chapter to module and command

| Chapter | Command | Module | Try It Yourself injections |
|---|---|---|---|
| 1 | `make ch01` | `haldenkit.reconcile`, `haldenkit.fixtures`, `haldenkit.lineage`, `haldenkit.definitions`, `haldenkit.decision_map`, `haldenkit.inject` | `--inject-consignment P24` |
| 2 | `make ch02` | `haldenkit.governance` | (the lab takes the owner away inside the chapter run) |
| 3 | `make ch03` | `haldenkit.value` | (the lab fails the map, then takes the owner away) |
| 4 | `make ch04` | `haldenkit.capability` | (the lab grades drafts and tries a bulk approval) |
| 5 | `make ch05` | `haldenkit.workflow_scoring` | (score, name, baseline, then break the baseline) |
| 6 | `make ch06` | `haldenkit.evidence_grades` | |
| 7 | `make ch07` | `haldenkit.claims` | |
| 8 | `make ch08` | `haldenkit.diagnostic` | |
| 9 | `make ch09` | `haldenkit.opmodel` | `--inject team-decider`, `--inject paused-clock` |
| 10 | `make ch10` | `haldenkit.catalogue_audit` | `--inject recrawl`, `--inject expired-licence` |
| 11 | `make ch11` | `haldenkit.interop` | `--inject vendor-bump`, `--inject ossie-migration`, `--inject team-owner` |
| 12 | `make ch12` | `haldenkit.timeuse` | `--inject quarter-end`, `--inject manager-observer` |
| 13 | `make ch13` | `haldenkit.estate`, `haldenkit.lineage` | `--inject no-schema`, `--inject guess-dynamic` |
| 14 | `make ch14` | `haldenkit.observed`, `haldenkit.lineage` | `--inject short-window`, `--inject count-inferred`, `--inject trust-declared` |
| 15 | `make ch15` | `haldenkit.conflicts`, `haldenkit.definitions` | `--inject rank-by-usage`, `--inject formula-only`, `--inject resolve-by-majority` |
| 16 | `make ch16` | `haldenkit.semantic_model`, `haldenkit.definitions` | `--inject grain-fanout`, `--inject calendar-in-code`, `--inject bare-name` |
| 17 | `make ch17` | `haldenkit.sensitive` | `--inject renamed-id`, `--inject model-says-clear`, `--inject fail-open` |
| 18 | `make ch18` | `haldenkit.readiness` | `--inject table-clock`, `--inject average-score`, `--inject field-only` |
| 19 | `make ch19` | `haldenkit.quality_contract` | `--inject one-tolerance`, `--inject unlabelled`, `--inject team-sets` |
| 20 | `make ch20` | `haldenkit.profiling` | `--inject gate-on-anomaly`, `--inject learn-from-dirty`, `--inject one-number` |
| 21 | `make ch21` | `haldenkit.incidents` | `--inject no-before-image`, `--inject humans-only-notice`, `--inject no-ordering` |
| 22 | `make ch22` | `haldenkit.contracts` | `--inject rename-in-place`, `--inject schema-only`, `--inject no-overlap` |
| 23 | `make ch23` | `haldenkit.freshness` | `--inject table-max`, `--inject caveat-only`, `--inject load-time-as-event-time` |
| 24 | `make ch24` | `haldenkit.gates` | `--inject expired-standard`, `--inject mean-score`, `--inject no-reconstructor` |
| 25 | `make ch25` | `haldenkit.harvester` | `--inject restate-name`, `--inject publish-on-similarity`, `--inject name-match-edge` |
| 26 | `make ch26` | `haldenkit.share` | `--inject count-the-stand-in`, `--inject retrieval-as-rule`, `--inject blunt-switch` |
| 27 | `python -m haldenkit ch27 --workdir data` | `haldenkit.calibration` | `--inject trust-the-score`, `--inject one-curve-for-all-classes`, `--inject fail-open-on-missing` |
| 28 | `python -m haldenkit ch28 --workdir data` | `haldenkit.evals` | `--inject average-score-gate`, `--inject grader-grades-itself`, `--inject golden-set-from-the-prompt-examples` |
| 29 | `python -m haldenkit ch29 --workdir data` | `haldenkit.shadow` | `--inject criteria-after-week-six`, `--inject count-with-no-baseline`, `--inject no-reviewer-limit` |
| 30 | `python -m haldenkit ch30 --workdir data` | `haldenkit.review_queue` | `--inject queue-sorted-by-age`, `--inject record-without-evidence`, `--inject limit-raised-at-quarter-end` |
| 31 | `python -m haldenkit ch31 --workdir data` | `haldenkit.semantic_layer` | `--inject direct-queries-open`, `--inject thesaurus-as-definition`, `--inject fail-open-on-missing` |
| 32 | `python -m haldenkit ch32 --workdir data` | `haldenkit.entitlement`, `haldenkit.gateway` | `--inject service-identity-reads-all`, `--inject threshold-only`, `--inject unclassified-default-open` |
| 33 | `python -m haldenkit ch33 --workdir data` | `haldenkit.context` | `--inject filter-after-retrieval`, `--inject authority-from-text`, `--inject no-version-check` |
| 34 | `python -m haldenkit ch34 --workdir data` | `haldenkit.nl2sql_eval` | `--inject fallback-to-direct`, `--inject no-preaggregation`, `--inject one-database` |
| 35 | `python -m haldenkit ch35 --workdir data` | `haldenkit.autopsy_layer` | `--inject classify-by-record`, `--inject bypass-for-sync`, `--inject exception-without-expiry` |
| 36 | `python -m haldenkit ch36 --workdir data` | `haldenkit.quality_agent` | `--inject bulk-approve`, `--inject service-credential-signs`, `--inject rules-unreviewed` |
| 37 | `python -m haldenkit ch37 --workdir data` | `haldenkit.entity` | `--inject bulk-merge`, `--inject bank-by-recency`, `--inject overwrite-local` |
| 38 | `python -m haldenkit ch38 --workdir data` | `haldenkit.autopsy_merge` | `--inject page-approve`, `--inject vendor-merge-side-effect`, `--inject survivor-markings` |
| 39 | `python -m haldenkit ch39 --workdir data` | `haldenkit.agent_contract` | `--inject description-unpinned`, `--inject memory-without-provenance`, `--inject freshness-without-definition` |
| 40 | `python -m haldenkit ch40 --workdir data` | `haldenkit.documents` | `--inject hide-as-permission`, `--inject label-from-text`, `--inject generated-as-evidence` |
| 41 | `python -m haldenkit ch41 --workdir data` | `haldenkit.retention` | `--inject delete-ignores-hold`, `--inject embedding-as-anonymous`, `--inject restore-without-ledger` |
| 42 | `python -m haldenkit ch42 --workdir data` | `haldenkit.obligations` | `--inject evidence-by-assertion`, `--inject pre-omnibus-dates`, `--inject headquarters-only` |
| 43 | `python -m haldenkit ch43 --workdir data` | `haldenkit.rai_tests` | `--inject approval-rate-as-oversight`, `--inject synthetic-population`, `--inject summary-first` |
| 44 | `python -m haldenkit ch44 --workdir data` | `haldenkit.never_list` | `--inject tests-by-agent`, `--inject fail-open-on-timeout`, `--inject remove-on-request` |
| 45 | `python -m haldenkit ch45 --workdir data` | `haldenkit.plane_schemas` | `--inject view-drift`, `--inject retry-without-idempotency`, `--inject breaking-event-change` |
| 46 | `python -m haldenkit ch46 --workdir data` | `haldenkit.surface_brain` | `--inject header-trust-old-version`, `--inject sponsor-leaves`, `--inject server-wide-kill` |
| 47 | `python -m haldenkit ch47 --workdir data` | `haldenkit.vendor_eval` | `--inject pointer-not-error`, `--inject token-passthrough`, `--inject silent-model-swap` |
| 48 | `python -m haldenkit ch48 --workdir data` | `haldenkit.acceptance` | `--inject done-without-never-list-test`, `--inject demo-as-acceptance`, `--inject skill-bump-without-baseline` |
| 49 | `python -m haldenkit ch49 --workdir data` | `haldenkit.handover` | `--inject feature-code-in-vendor-repository`, `--inject duty-not-in-runbook`, `--inject one-name-three-items` |
| 50 | `python -m haldenkit ch50 --workdir data` | `haldenkit.costing` | `--inject analogue-in-headline`, `--inject bakeoff-on-vendor-data`, `--inject account-cap-only` |
| 51 | `python -m haldenkit ch51 --workdir data` | `haldenkit.copperfield` | `--inject no-entitlement-source`, `--inject one-person-runs-and-decides`, `--inject golden-set-of-twenty` |
| 52 | `python -m haldenkit ch52 --workdir data` | `haldenkit.sector_cards` | `--inject bank-rulebook-copied`, `--inject role-equals-job-title`, `--inject one-retention-clock` |
| 53 | `python -m haldenkit ch53 --workdir data` | `haldenkit.skills_map` | `--inject title-assigns-duty`, `--inject key-person-leaves`, `--inject keywords-instead-of-case` |
| 54 | `python -m haldenkit ch54 --workdir data` | `haldenkit.adoption` | `--inject script-user`, `--inject tried-as-adopted`, `--inject resistance-as-training` |
| 55 | `python -m haldenkit ch55 --workdir data` | `haldenkit.assurance_pack` | `--inject pasted-figure`, `--inject stale-lineage`, `--inject mapping-by-name` |
| 56 | `python -m haldenkit ch56 --workdir data` | `haldenkit.board_pack` | `--inject derived-inherits-best`, `--inject moved-baseline`, `--inject blank-gate-is-green` |
| 57 | `python -m haldenkit ch57 --workdir data` | `haldenkit.roadmap` | `--inject dependency-after`, `--inject no-stop-rule`, `--inject capacity-blind` |
| 58 | `python -m haldenkit ch58 --workdir data` | `haldenkit.outcome_ledger` | `--inject silent-drop`, `--inject hindsight-replan`, `--inject benefit-before-delivery` |
| 59 | `halden-kit ch59` | `haldenkit.interview_index` | `unbacked-claim`, `one-sided-script`, `missing-probe` |

`make ch27` through `make ch41` are also defined, and are equivalent to the `python -m haldenkit` commands above. The SQL under `pipelines/inventory/` is the Chapter 1 finance pipeline the reconciliation lab runs.

Paper exercises in the book (written questions, no command) are not reproduced here.

## Licence

No licence has been chosen yet, so this repository has no `LICENSE` file. All rights are reserved by Rajesh Ranjan Mahapatra until a licence is added. The book's text and figures are not part of this repository.
