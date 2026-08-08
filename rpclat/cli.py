'''Command line entry point for the JSON-RPC latency probe.'''

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys

from .probe import ProbeError, parse_endpoints, run_probe, summarize
from .store import connect, latest_runs, save_run


def build_parser():
    parser = argparse.ArgumentParser(
        prog='rpclat',
        description='Measure JSON-RPC latency and block freshness per endpoint.',
    )
    parser.add_argument('endpoints', help='file with one endpoint per line')
    parser.add_argument('--samples', type=int, default=5, help='calls per endpoint')
    parser.add_argument('--timeout', type=float, default=5.0, help='seconds per call')
    parser.add_argument('--db', default=None, help='sqlite file for run history')
    parser.add_argument('--json', action='store_true', help='print json summary')
    parser.add_argument('--history', action='store_true', help='print recent runs')
    return parser


def _cell(value, width, fmt='{}'):
    text = '-' if value is None else fmt.format(value)
    return '{:>{}}'.format(text, width)


def format_table(summary):
    header = '{:<16}{:>6}{:>9}{:>9}{:>10}{:>6}'.format(
        'endpoint', 'ok', 'p50 ms', 'max ms', 'head', 'lag'
    )
    lines = [header, '-' * len(header)]
    for row in summary['endpoints']:
        name = row['name'][:15]
        ok = '{}/{}'.format(row['ok'], row['samples'])
        lines.append('{:<16}{:>6}{}{}{}{}'.format(
            name,
            ok,
            _cell(row['p50_ms'], 9, '{:.1f}'),
            _cell(row['max_ms'], 9, '{:.1f}'),
            _cell(row['head'], 10),
            _cell(row['lag'], 6),
        ))
    return '\n'.join(lines)


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.samples < 1:
        print('rpclat: --samples must be at least 1', file=sys.stderr)
        return 2
    if args.timeout <= 0:
        print('rpclat: --timeout must be positive', file=sys.stderr)
        return 2
    try:
        endpoints = parse_endpoints(args.endpoints)
    except (ProbeError, OSError) as exc:
        print('rpclat: {}'.format(exc), file=sys.stderr)
        return 2
    started_at = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    reports = run_probe(endpoints, samples=args.samples, timeout=args.timeout)
    summary = summarize(reports)
    if args.db:
        connection = connect(args.db)
        try:
            save_run(connection, summary, args.samples, started_at)
            if args.history:
                for run in latest_runs(connection):
                    print('run {} {} samples={} best={}'.format(*run))
        finally:
            connection.close()
    if args.json:
        print(json.dumps(summary, indent=2))
    else:
        print(format_table(summary))
    return 0 if any(row['ok'] for row in summary['endpoints']) else 1


if __name__ == '__main__':
    raise SystemExit(main())
