import unittest
from src.desk import telemetry as t


class Analysis(unittest.TestCase):
    def test_match(self):
        series = [dict(second=i,apps={name:[70,100]},disk=9,ram=50,core=99,cpu=70)
                  for i,name in [(1,"alpha"),(2,"beta")]]
        data = b"seconds,frame_ms\n0.8,35\n1,8\n"
        self.assertIn("beta", t.correlate(data,series,.5,100))
        self.assertNotIn("beta", t.correlate(data,series,0,100))
        self.assertIn("alpha",t.describe(series))
        for rows in [b"seconds,frame_ms\n0,nan",b"ProcessID,seconds,frame_ms\n1,1,50\n2,2,60"]:
            with self.assertRaises(ValueError):
                t.correlate(rows,series,0,100)

    def test_config(self):
        self.assertEqual(t.preferences(b'{"token":"test","editor.fontSize":14,"credentials":{}}'),
                         '{\n  "editor.fontSize": 14\n}')
        with self.assertRaises(ValueError):
            t.preferences(b'{"token":"x"}')

    def test_manifest(self):
        result = t.dependencies({"requirements.txt":b"Demo==1\ndemo==2\n--index-url private",
                                 "package.json":b'{"dependencies":{"abc":"1.0.0"}}'})
        self.assertIn("多个约束",result)
        self.assertIn("npm abc",result)
        self.assertNotIn("private",result)

    def test_rtt(self):
        self.assertIn("有效响应 2/3",t.network_csv(b"rtt_ms\n20\n-1\n10"))
        with self.assertRaises(ValueError):
            t.network_csv(b"rtt_ms\n-2")

    def test_cancel(self):
        def abort():
            raise InterruptedError()
        with self.assertRaises(InterruptedError):
            t.sample(2,abort)
