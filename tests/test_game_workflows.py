from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

from src.assistant.catalog import Context
from src.companion import games, GAMES, news, requested, replay, transfer
from src.companion.game_panel import GamePanel
from src.companion.records import Records


def check():
    pass


class GameWorkflows(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.db = Records(self.root/"profiles.db")
        self.game = self.root/"steamapps/common/test"
        self.mods = self.game/"mods"
        self.mods.mkdir(parents=True)
        (self.mods/"a.jar").write_bytes(b"data")
        (self.game/"options.txt").write_text("renderDistance:12\npassword:secret\n")

    def test_registered(self):
        host = Mock()
        host.catalog.games = {}
        host.screenshot_panel.library.path = self.root/"main.db"
        with patch("src.everyday.panels.tk"), patch("src.everyday.panels.ttk"), \
                patch("src.everyday.panels.ScrolledText"), patch("src.companion.base.ttk"), \
                patch("src.companion.game_panel.ttk"), patch("src.companion.game_panel.probe") as probe:
            for key,(title,_) in GAMES.items():
                self.assertEqual(requested(title),key)
                self.assertFalse(GamePanel(Mock(),host,key).busy)
            probe.assert_not_called()
        self.assertIsNone(requested("/pc 游戏迁移"))

    def test_fields(self):
        self.assertEqual(games.settings("settings.json",b'{"g":{"width":1920},"email":"me"}'),{"宽度":"1920"})
        self.assertEqual(games.settings("cs2_video.txt",b'"setting.mat_vsync" "1"'),{"垂直同步":"1"})
        self.assertEqual(games.settings("x.ini",b"sg.ShadowQuality=2"),{"阴影":"2"})
        self.assertIn("核对",games.settings("x.ini",b"width=2\nwidth=1")["宽度"])

    def test_history(self):
        data = dict(games.inspect_folder(self.game,check),version="one",fps=90)
        self.assertNotIn("secret",str(data))
        with self.assertRaises(ValueError):
            self.db.add("profile","x","one",data)
        n = self.db.add("profile","x","one",data,confirmed=True)
        with self.assertRaises(ValueError):
            self.db.get("profile","y",n)
        (self.mods/"a.jar").write_bytes(b"new!")
        (self.game/"options.txt").write_text("renderDistance:10\n")
        new = dict(games.inspect_folder(self.game,check),version="two")
        report = games.compare(self.db.get("profile","x",n),new)
        self.assertIn("12 → 10",report)
        self.assertIn("MOD 变化",report)
        with self.assertRaises(ValueError):
            games.compare(data,dict(new,partial=True))
        self.db.remove("profile","x",n)
        self.assertFalse(self.db.rows("profile","x"))

    def test_fit_and_crash(self):
        self.assertIn("90%",games.fit(dict(cpu="A",gpu=["B"]),2560,1440,120,65,20,99))
        log = self.root/"trace.log"
        log.write_text("PRIVATE: vcruntime\nIncompatible mods")
        report = games.crash_logs(Context(self.root,inputs=(str(log),)))
        self.assertIn("运行库",report)
        self.assertIn("MOD",report)
        self.assertNotIn("PRIVATE",report)

    def test_move(self):
        plan = transfer.prepare(self.game,self.root,check)
        self.assertIn("Steam",plan.launcher)
        with self.assertRaises(ValueError):
            transfer.copy_game(plan,check)
        transfer.copy_game(plan,check,confirmed=True)
        folder, = self.root.glob("ICT-game-*")
        self.assertEqual((folder/"test/mods/a.jar").read_bytes(),b"data")
        self.assertEqual(len(json.loads((folder/"manifest.json").read_text())),2)
        (self.game/"new").touch()
        with self.assertRaises(ValueError):
            transfer.copy_game(plan,check,confirmed=True)
        with self.assertRaises(ValueError):
            transfer.prepare(self.game,self.mods,check)

    def test_network(self):
        self.assertIn("波动 2.0",games.network([1,3,-1,400],None,None))
        self.assertIn("后台下载",games.network([-1]*3,4000000,1))

    def test_match(self):
        self.assertIn("50.0%",replay.matches(b"map,result,score\na,win,1\na,loss,2"))
        with self.assertRaises(ValueError):
            replay.matches(b"result,score\nwin,nan")

    @unittest.skipUnless(shutil.which("ffmpeg"),"FFmpeg unavailable")
    def test_clip(self):
        video = self.root/"test.mp4"
        subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","color=c=black:s=96x96:d=1",
                        "-f","lavfi","-i","color=c=white:s=96x96:d=1","-filter_complex",
                        "[0:v][1:v]concat=n=2:v=1:a=0",str(video)],check=True)
        token = replay.identity(video)
        self.assertEqual(replay.highlights(replay.render(video,token,0,10,check))[0][0],1)
        data = replay.render(video,token,0,1,check,clip=True)
        self.assertIn(b"vide",data)
        with self.assertRaises(ValueError):
            replay.render(video,token,5,1,check,clip=True)
        video.write_bytes(b"x")
        with self.assertRaises(ValueError):
            replay.render(video,token,0,1,check)

    def test_maintenance(self):
        api = Mock()
        record = dict(method="search",title="hello",excerpt="public",url="https://example.org")
        payload = dict(status="completed",checked_at="2026-01-01T00:00:00+00:00",records=[record])
        def save():
            return news.commit(self.db,api,"x","patches",payload,confirmed=True)
        self.assertEqual(save(),1)
        self.assertEqual(save(),0)
        api.save_public_update.assert_called_once()
        record["excerpt"] = "changed"
        self.assertEqual(save(),1)
        self.assertEqual(news.due(self.db,"x",datetime(2026,1,8,tzinfo=timezone.utc))[0][1],"待复查")
        record["excerpt"] = ""
        with self.assertRaises(ValueError):
            save()

    def test_source_updated_during_copy(self):
        plan = transfer.prepare(self.game,self.root,check)
        original = transfer.stream_hash

        def new_file(*args):
            value = original(*args)
            (self.game/"update").touch()
            return value
        with patch.object(transfer,"stream_hash",side_effect=new_file), self.assertRaisesRegex(ValueError,"源目录清单"):
            transfer.copy_game(plan,check,confirmed=True)
        self.assertFalse(list(self.root.glob("ICT-game-*/manifest.json")))

    def test_trials_are_scoped(self):
        from src.performance_tuning import TuningLog
        path = self.root/"perf.sqlite3"
        log = TuningLog(path)
        for game in ("own","other"):
            log.begin(game,111,game+"-scene",90,30,{"aa":"on"},complete=True)
        text = games.trials(path,"own")
        self.assertIn("own-scene",text)
        self.assertNotIn("other-scene",text)
