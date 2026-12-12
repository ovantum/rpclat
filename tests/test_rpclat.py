import tempfile
import unittest
from pathlib import Path

from rpclat.cli import build_parser, format_table, main
from rpclat.probe import (
    Endpoint,
    ProbeError,
    Report,
    Sample,
    parse_endpoints,
    percentile,
    summarize,
)


def make_report(name, latencies, blocks):
    report = Report(endpoint=Endpoint(name=name, url='http://{}.local'.format(name)))
    for latency, block in zip(latencies, blocks):
        report.samples.append(Sample(ok=True, latency_ms=latency, block=block))
    return report


class ParseEndpointsTest(unittest.TestCase):
    def write(self, text):
        handle = tempfile.NamedTemporaryFile('w', suffix='.txt', delete=False)
        handle.write(text)
        handle.close()
        self.addCleanup(Path(handle.name).unlink)
        return handle.name

    def test_name_and_url_pairs(self):
        path = self.write('local http://127.0.0.1:8545\n')
        self.assertEqual(parse_endpoints(path)[0].name, 'local')

    def test_bare_url_uses_host(self):
        path = self.write('http://127.0.0.1:8545\n')
        self.assertEqual(parse_endpoints(path)[0].name, '127.0.0.1_8545')

    def test_comments_and_blanks_are_skipped(self):
        path = self.write('# note\n\nlocal http://127.0.0.1:8545 # inline\n')
        self.assertEqual(len(parse_endpoints(path)), 1)

    def test_duplicate_name_rejected(self):
        path = self.write('a http://127.0.0.1:1\na http://127.0.0.1:2\n')
        with self.assertRaises(ProbeError):
            parse_endpoints(path)

    def test_three_fields_rejected(self):
        path = self.write('a b http://127.0.0.1:1\n')
        with self.assertRaises(ProbeError):
            parse_endpoints(path)

    def test_empty_file_rejected(self):
        with self.assertRaises(ProbeError):
            parse_endpoints(self.write('\n'))


class StatsTest(unittest.TestCase):
    def test_percentile_of_empty(self):
        self.assertIsNone(percentile([], 0.5))

    def test_percentile_middle(self):
        self.assertEqual(percentile([10, 20, 30], 0.5), 20)

    def test_summary_reports_lag(self):
        reports = [
            make_report('fast', [10, 12], [100, 100]),
            make_report('slow', [30], [97]),
        ]
        summary = summarize(reports)
        self.assertEqual(summary['best_block'], 100)
        self.assertEqual(summary['endpoints'][1]['lag'], 3)

    def test_failed_samples_do_not_count(self):
        report = Report(endpoint=Endpoint(name='x', url='http://x.local'))
        report.samples = [Sample(ok=False, latency_ms=9.0, error='timeout')]
        self.assertEqual(report.latencies, [])
        self.assertEqual(summarize([report])['endpoints'][0]['ok'], 0)

    def test_all_failed_has_no_best_block(self):
        report = Report(endpoint=Endpoint(name='down', url='http://down.local'))
        report.samples = [Sample(ok=False, latency_ms=12.0, error='boom')]
        summary = summarize([report])
        self.assertIsNone(summary['best_block'])
        self.assertIsNone(summary['endpoints'][0]['lag'])


class CliTest(unittest.TestCase):
    def test_defaults(self):
        args = build_parser().parse_args(['endpoints.txt'])
        self.assertEqual(args.samples, 5)
        self.assertIsNone(args.db)

    def test_zero_samples_exits_two(self):
        self.assertEqual(main(['endpoints.txt', '--samples', '0']), 2)

    def test_zero_timeout_exits_two(self):
        self.assertEqual(main(['endpoints.txt', '--timeout', '0']), 2)

    def test_missing_file_exits_two(self):
        self.assertEqual(main(['missing-endpoints.txt']), 2)

    def test_table_contains_endpoint(self):
        summary = summarize([make_report('fast', [10], [100])])
        self.assertIn('fast', format_table(summary))


if __name__ == '__main__':
    unittest.main()
