import unittest

from src.game_performance import analyze, compare, graphics_context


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

    def test_graphics_context_for_gpu_and_missing_capture(self):
        report = self.run_sample(frames(35, gpu=32))
        context = graphics_context(report, settings={"3D 渲染比例": "100%"})
        self.assertEqual(context["confirmed_settings"], {"3D 渲染比例": "100%"})
        self.assertEqual(list(context["manual"]["sections"]), ["decision", "resolution"])
        self.assertIn("DLSS", context["manual"]["sections"]["resolution"]["body"])
        for topic in context["manual"]["catalog"]:
            self.assertIn(topic, graphics_context(report, topics=[topic])["manual"]["sections"])
        with self.assertRaises(ValueError):
            graphics_context(report, topics=["../unrelated"])
        missing = graphics_context(self.run_sample([]), topics=["textures"])
        self.assertEqual(list(missing["manual"]["sections"]), ["decision"])
