'''Latency and block freshness probes for JSON-RPC endpoints.'''

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

DEFAULT_TIMEOUT = 5.0
BLOCK_METHOD = 'eth_blockNumber'


class ProbeError(RuntimeError):
    '''Raised when an endpoint cannot answer a JSON-RPC call.'''


@dataclass(frozen=True)
class Endpoint:
    name: str
    url: str


@dataclass
class Sample:
    ok: bool
    latency_ms: float
    block: Optional[int] = None
    error: Optional[str] = None


@dataclass
class Report:
    endpoint: Endpoint
    samples: List[Sample] = field(default_factory=list)

    @property
    def ok_count(self) -> int:
        return sum(1 for sample in self.samples if sample.ok)

    @property
    def latencies(self) -> List[float]:
        return [sample.latency_ms for sample in self.samples if sample.ok]

    @property
    def head_block(self) -> Optional[int]:
        blocks = [s.block for s in self.samples if s.ok and s.block is not None]
        return max(blocks) if blocks else None


def _default_name(url):
    host = url.split('://', 1)[-1].split('/', 1)[0]
    return host.replace(':', '_') or 'endpoint'


def parse_endpoints(path):
    '''Read name/url pairs from a text file, one endpoint per line.'''
    endpoints = []
    seen = set()
    text = Path(path).read_text(encoding='utf-8')
    for raw in text.splitlines():
        line = raw.split('#', 1)[0].strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) == 1:
            name, url = _default_name(parts[0]), parts[0]
        elif len(parts) == 2:
            name, url = parts
        else:
            raise ProbeError('bad endpoint line: ' + repr(raw))
        if not url.startswith(('http://', 'https://')):
            raise ProbeError('unsupported scheme: ' + url)
        if name in seen:
            raise ProbeError('duplicate endpoint name: ' + name)
        seen.add(name)
        endpoints.append(Endpoint(name=name, url=url))
    if not endpoints:
        raise ProbeError('no endpoints found in ' + str(path))
    return endpoints


def rpc_call(url, method=BLOCK_METHOD, params=None, timeout=DEFAULT_TIMEOUT):
    payload = {'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params or []}
    body = json.dumps(payload).encode('utf-8')
    request = urllib.request.Request(
        url, data=body, headers={'Content-Type': 'application/json'}
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read()
    except (urllib.error.URLError, OSError) as exc:
        raise ProbeError(str(exc)) from exc
    try:
        decoded = json.loads(raw.decode('utf-8'))
    except (UnicodeDecodeError, ValueError) as exc:
        raise ProbeError('invalid json response') from exc
    if 'error' in decoded:
        raise ProbeError(str(decoded['error']))
    if 'result' not in decoded:
        raise ProbeError('missing result field')
    return decoded['result']


def probe_once(endpoint, timeout=DEFAULT_TIMEOUT):
    started = time.perf_counter()
    try:
        block = int(rpc_call(endpoint.url, timeout=timeout), 16)
    except (ProbeError, TypeError, ValueError) as exc:
        elapsed = (time.perf_counter() - started) * 1000.0
        return Sample(ok=False, latency_ms=round(elapsed, 2), error=str(exc))
    elapsed = (time.perf_counter() - started) * 1000.0
    return Sample(ok=True, latency_ms=round(elapsed, 2), block=block)


def run_probe(endpoints, samples=5, timeout=DEFAULT_TIMEOUT):
    reports = []
    for endpoint in endpoints:
        report = Report(endpoint=endpoint)
        for _ in range(samples):
            report.samples.append(probe_once(endpoint, timeout=timeout))
        reports.append(report)
    return reports


def percentile(values, fraction):
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    index = int(round(fraction * (len(ordered) - 1)))
    return ordered[min(index, len(ordered) - 1)]


def summarize(reports):
    '''Collapse per-endpoint samples into one comparable row each.'''
    heads = [report.head_block for report in reports if report.head_block is not None]
    best = max(heads) if heads else None
    rows = []
    for report in reports:
        latencies = report.latencies
        head = report.head_block
        rows.append({
            'name': report.endpoint.name,
            'url': report.endpoint.url,
            'ok': report.ok_count,
            'samples': len(report.samples),
            'min_ms': min(latencies) if latencies else None,
            'p50_ms': percentile(latencies, 0.5),
            'max_ms': max(latencies) if latencies else None,
            'head': head,
            'lag': None if best is None or head is None else best - head,
        })
    return {'best_block': best, 'endpoints': rows}
