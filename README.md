# rpclat

Small probe that checks how fast a JSON-RPC endpoint answers and how far its
head block lags behind the best endpoint in the list. I built it while learning
how public RPC providers behave under repeated calls.

## What it does

- Reads endpoints from a text file, one per line.
- Accepts `name url` pairs, or a bare URL where the host becomes the name.
- Skips blank lines and anything after a `#` on a line.
- Calls `eth_blockNumber` N times per endpoint and times each call.
- Reports min, p50 and max latency in milliseconds.
- Reports the head block per endpoint and the lag against the best block.
- Can store every run in a SQLite file so runs stay comparable.

## Usage

```
python -m rpclat.cli endpoints.txt --samples 5
```

Example `endpoints.txt`:

```
local http://127.0.0.1:8545
backup http://127.0.0.1:8546
```

Add `--json` for machine readable output, `--db runs.sqlite3` to keep history,
and `--history` to print the last five stored runs.

## Edge cases

- A call that times out or returns a JSON-RPC error is counted as failed and
  is left out of the latency list.
- Duplicate endpoint names stop the run with exit code 2.
- Exit code 1 means every endpoint failed, 0 means at least one answered.
- `--samples` must be at least 1 and `--timeout` must be positive.

## Notes and limits

- Only `eth_blockNumber` is queried, so the numbers say nothing about
  `eth_call` or log queries.
- Latency is measured from this machine, not from a neutral vantage point.
- The first sample of a run includes the TLS handshake, so it is often slower.
- No retries: one slow response is one slow sample.

## Tests

```
python -m unittest discover -s tests -v
```

Source: https://github.com/ovantum/rpclat
