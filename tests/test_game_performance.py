import unittest

from src.game_performance import analyze, compare


def frames(ms, count=600, chain="game", pid="42", gpu="NA"):
    return [dict(ProcessID=pid, Application="Example.exe", SwapChainAddress=chain,
                 msBetweenPresents=str(ms), msGPUActive=gpu, TimeInSeconds=i*ms/1000)
            for i in range(count)]


class PerformanceTest(unittest.TestCase):
    def run_sample(self, rows, samples=()):
        return analyze(rows, 42, 60, "same route", samples)

    def test_primary_chain_and_scope(self):
        report = self.run_sample(frames(16) + frames(300, 20, "overlay") +
                                 frames(300, pid="99"))
        self.assertEqual((report["status"], report["p99_ms"]), ("within_target", 16))

    def test_missing_metrics_and_ambiguous_chains(self):
        self.assertEqual(self.run_sample(frames(16, 10))["status"], "insufficient")
        self.assertEqual(self.run_sample(frames(16) + frames(17, chain="other"))["status"],
                         "insufficient")
        report = self.run_sample(frames(40))
        self.assertIn("WPR", report["suggested_trials"][0])
        self.assertEqual(report["long_frames"], 600)

    def test_gpu_and_memory_evidence(self):
        report = self.run_sample(frames(35, gpu=32), [(60, 1, 100)]*8)
        self.assertEqual(len(report["suggested_trials"]), 2)
        self.assertEqual(report["worst_frames"][0]["interval_ms"], 35)

    def test_retest(self):
        a = self.run_sample(frames(40, 250))
        b = self.run_sample(frames(16, 625))
        self.assertEqual(compare(a, b)["status"], "observed_improvement")
        self.assertEqual(compare(b, a)["status"], "observed_regression")
        self.assertEqual(compare(a, dict(b, scene="menu"))["status"], "incomparable")
        self.assertEqual(compare(a, a)["status"], "inconclusive")
