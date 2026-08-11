from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Iterable

from .store import UsageRecord, add_usage, open_store, totals


PRICE_KEYS = ('input_per_1k', 'output_per_1k')


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog='costrep', description='Aggregate token usage into daily cost tables.')
    parser.add_argument('usage', type=Path, help='JSONL file with token usage records')
    parser.add_argument('--prices', type=Path, required=True, help='JSON file with per-1k token prices')
    parser.add_argument('--db', type=Path, default=Path('costrep.sqlite3'), help='SQLite store path')
    parser.add_argument('--since', help='Only report days on or after YYYY-MM-DD')
    parser.add_argument('--json', action='store_true', help='Emit rows as JSON instead of a table')
    return parser.parse_args(argv)


def _day_from_timestamp(value: str) -> str:
    try:
        return datetime.fromisoformat(value.replace('Z', '+00:00')).date().isoformat()
    except ValueError as exc:
        raise ValueError(f'invalid timestamp: {value!r}') from exc


def read_usage(path: Path) -> list[UsageRecord]:
    records: list[UsageRecord] = []
    with path.open(encoding='utf-8') as handle:
        for line_no, raw in enumerate(handle, 1):
            line = raw.strip()
            if not line:
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f'line {line_no}: invalid json') from exc
            if not isinstance(item, dict):
                raise ValueError(f'line {line_no}: expected an object')
            try:
                model = str(item['model'])
                input_tokens = int(item.get('input_tokens', 0))
                output_tokens = int(item.get('output_tokens', 0))
                day = _day_from_timestamp(str(item['timestamp']))
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError(f'line {line_no}: {exc}') from exc
            if input_tokens < 0 or output_tokens < 0:
                raise ValueError(f'line {line_no}: token counts must be non-negative')
            records.append(UsageRecord(day, model, input_tokens, output_tokens))
    return records


def load_prices(path: Path) -> dict[str, dict[str, float]]:
    data = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(data, dict):
        raise ValueError('prices must be a JSON object')
    prices: dict[str, dict[str, float]] = {}
    for model, raw in data.items():
        if not isinstance(model, str) or not isinstance(raw, dict):
            raise ValueError('each price entry needs a model name and object')
        price: dict[str, float] = {}
        for key in PRICE_KEYS:
            try:
                value = float(raw.get(key, 0))
            except (TypeError, ValueError) as exc:
                raise ValueError(f'{model}: {key} must be numeric') from exc
            if value < 0:
                raise ValueError(f'{model}: {key} must be non-negative')
            price[key] = value
        prices[model] = price
    return prices


def cost(row: dict[str, object], prices: dict[str, dict[str, float]]) -> float | None:
    model = str(row['model'])
    price = prices.get(model)
    if price is None:
        return None
    input_tokens = int(row['input_tokens'])
    output_tokens = int(row['output_tokens'])
    return (input_tokens / 1000) * price['input_per_1k'] + (output_tokens / 1000) * price['output_per_1k']


def format_table(rows: Iterable[dict[str, object]], prices: dict[str, dict[str, float]]) -> str:
    header = 'day        model               input     output       cost'
    lines = [header]
    total = 0.0
    missing = False
    for row in rows:
        amount = cost(row, prices)
        if amount is None:
            missing = True
            cost_text = 'missing'
        else:
            total += amount
            cost_text = f'{amount:.6f}'
        day = str(row['day'])
        model = str(row['model'])[:20]
        input_tokens = int(row['input_tokens'])
        output_tokens = int(row['output_tokens'])
        lines.append(f'{day:10} {model:20} {input_tokens:10d} {output_tokens:10d} {cost_text:>10}')
    lines.append('')
    lines.append(f'total cost: {total:.6f}')
    if missing:
        lines.append('some models have no price entry')
    return chr(10).join(lines)


def run(args: argparse.Namespace) -> int:
    try:
        prices = load_prices(args.prices)
        records = read_usage(args.usage)
        conn = open_store(args.db)
        try:
            add_usage(conn, records)
            rows = totals(conn, since=args.since)
        finally:
            conn.close()
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f'costrep: {exc}', file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(rows, indent=2))
    else:
        print(format_table(rows, prices))
    return 0


def main(argv: list[str] | None = None) -> int:
    return run(parse_args(argv))


if __name__ == '__main__':
    raise SystemExit(main())
