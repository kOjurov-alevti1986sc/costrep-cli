# costrep-cli

Reads token usage JSONL and stores daily totals in SQLite. A prices file maps each model to input and output rates per 1,000 tokens, then the CLI prints per-day and per-model cost tables.

```sh
python -m costrep usage.jsonl --prices prices.json
```

The default store is `costrep.sqlite3`; pass `--db` to keep reports in a project-specific archive.

Pass `--since YYYY-MM-DD` to limit the table to recent days.
