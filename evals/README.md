# Evaluation

50 conversations are defined in [eval_cases.py](../api/tests/eval_cases.py): orders, refunds, policies,
security, and out-of-scope requests. Each run gets a fresh demo account and is rolled back afterwards.

Grading is deterministic. It checks required and forbidden wording, which tool ran, which policy section was
cited, and how many refunds or tickets were created. Saved answers are graded again on every report, so scores
follow the current rules.

```bash
docker compose run --rm eval qwen            # run, or continue where the quota ran out
docker compose run --rm eval --report qwen   # show a saved result without using quota
```

| File in `results/` | Contents |
|---|---|
| `qwen` | Main Qwen 3.8 27B run, 16 cases |
| `qwen-none`, `qwen-default` | Early check of non-thinking and default modes, before prompt fixes |
| `qwen-perbaikan`, `qwen-perbaikan-2` | Rejected fix: asking the model to correct a false claim |
| `qwen-paksa` | Fix in use: requiring a tool call after a false claim |
| `cadangan-awal`, `cadangan-akhir` | gpt-oss-20b, before and after prompt fixes |
| `utama` | gpt-oss-120b, 5 cases |

The runs cover different cases and versions of the agent, so their scores are not a fair model comparison.
