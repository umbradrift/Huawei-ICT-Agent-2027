import json
import os
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from zipfile import ZipFile

from src.assistant.builtin import build
from src.assistant.catalog import Context
from src.assistant.outputs import verified_files
from src.assistant.tasks import Journal, Session, step
from src.desk.execution import (failure, preview, resize, retry_tail, run_segment,
                                 segment, undo_chain, undo_plan)
from src.desk.flows import route
from src.desk.objectives import compact_option, describe, parse
from src.desk.planning import propose

REPORT = "找出昨天写的实验报告，转成 PDF，压到 5 MB 以内，按学号命名，保留原稿，不提交"
DIFF = "找到最近两份同名的实验报告，对比正文，帮我选适合交的那一份"
PACK = "把老师的通知整理成提交清单，核对材料是否齐全，压缩到 20 MB 以内"


class Delivery(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = Journal(self.root/"tasks.db")
        self.catalog = build()
        self.sample = self.root/"私人实验报告.txt"
        self.sample.write_text("第一章\n实验成功\n",encoding="utf8")
        stamp = (datetime.now()-timedelta(days=1)).timestamp()
        os.utime(self.sample,(stamp,stamp))

    def create(self, goal=REPORT):
        return Session.create(self.db,self.catalog,goal)

    def ctx(self, *paths, text=""):
        return Context(self.root,inputs=paths,destination=self.root,text=text)

    def search(self, compact=False):
        t = self.create()
        plan = propose(t)
        t.plan(compact_option(t,plan) if compact else plan)
        t.perform(Context(self.root,root=self.root))
        self.assertEqual(t.file_count(t.s["results"][0]),1)
        return t

    def test_goals(self):
        for goal,keys in [
            (REPORT,["dated_find","report_pdf","fit_copy","named_copy"]),
            (DIFF,["dated_find","versions_diff"]),
            (PACK,["checked_zip"]),
            ("继续上次的华为比赛项目，找到上次没做完的事，恢复工作窗口",["projects","checkpoint"])]:
            t = self.create(goal)
            self.assertEqual([s["tool"] for s in propose(t)],keys)
            t.plan(propose(t))
        self.assertEqual(propose(self.create())[2]["args"]["maximum"],5000000)
        self.assertEqual(propose(self.create(PACK))[0]["args"]["maximum"],20000000)

    def test_full_chain_and_rollback(self):
        (self.root/"今天实验报告.txt").write_bytes(b"test")
        for compact in (False,True):
            t = self.search(compact)
            snapshot = segment(t)
            self.assertIn("结果 #1",preview(t,snapshot[1]))
            run_segment(t,snapshot,self.ctx(self.sample),"A002345",approved=True)
            self.assertEqual(t.s["state"],"ready",t.private)
            last = t.s["results"][-1]
            file, = verified_files(last["receipt"])
            self.assertEqual(file.name,"A002345.pdf")
            self.assertTrue(file.read_bytes().startswith(b"%PDF"))
            self.assertLessEqual(file.stat().st_size,5000000)
            for hidden in ("A002345","私人","实验成功",str(self.root)):
                self.assertNotIn(hidden,json.dumps(t.payload(),ensure_ascii=False))
            t.decide(dict(action="finish",answer="已生成",evidence=[last["id"]]))
            self.assertEqual(t.s["state"],"ask")
            t.note("重新核对")
            t.decide(dict(action="finish",answer="已生成",evidence=[r["id"] for r in t.s["results"]]))
            self.assertEqual(t.s["state"],"done",t.s["question"])
            self.assertIn("4/4",describe(t.s))
            rows = undo_plan(t,2)
            self.assertEqual([r["id"] for r in rows],list(range(last["id"],1,-1)))
            undo_chain(t,rows,lambda:False,approved=True)
            self.assertFalse(file.exists())
            self.assertTrue(self.sample.exists())
            self.assertTrue(all(r["status"]=="withdrawn" for r in t.s["results"][1:]))

    def test_rollback_checks_every_output_before_moving(self):
        t = self.search()
        run_segment(t,segment(t),self.ctx(self.sample),"12345",approved=True)
        rows = undo_plan(t,2)
        old, = verified_files(rows[-1]["receipt"])
        new, = verified_files(rows[0]["receipt"])
        old.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            undo_chain(t,rows,lambda:False,approved=True)
        self.assertTrue(new.exists())

    def test_approval_revision_and_limits(self):
        t = self.search()
        before = segment(t)
        with self.assertRaises(ValueError):
            run_segment(t,before,self.ctx(self.sample))
        other = self.search()
        with self.assertRaises(ValueError):
            run_segment(other,before,self.ctx(self.sample),"123",approved=True)
        self.assertTrue(resize(t,"改成 2 MiB"))
        self.assertEqual(t.s["queue"][1]["args"],{"maximum":2097152})
        self.assertEqual([i["source"] for i in t.s["queue"]],[1,2,3])
        with self.assertRaises(ValueError):
            run_segment(t,before,self.ctx(self.sample),approved=True)
        self.assertFalse(resize(t,"改成 5 MB，另加一份"))
        self.assertFalse(list(self.root.glob("ICT-*")))
        with self.assertRaises(ValueError):
            resize(t,"改成500MB")

    def test_no_automatic_retry_and_local_failure(self):
        t = self.search()
        t.catalog.handlers["report_pdf"] = Mock(side_effect=PermissionError("private"))
        run_segment(t,segment(t),self.ctx(self.sample),"123",approved=True)
        self.assertEqual(t.s["results"][-1]["status"],"failed")
        self.assertIn("访问被拒绝",t.s["results"][-1]["fact"])
        self.assertNotIn("private",json.dumps(t.payload()))
        self.assertEqual(t.s["queue"],[])
        tail = retry_tail(t)
        self.assertEqual([i["source"] for i in tail],[1,3,4])
        self.assertEqual(tail,propose(t))
        t.note("不需要重试")
        self.assertFalse(retry_tail(t))
        self.assertIn("超时",failure(TimeoutError()))

    def test_changed_scope_and_stop(self):
        t = self.search()
        ctx = self.ctx(self.sample)
        ctx.cancel = lambda: True
        run_segment(t, segment(t), ctx, "123", approved=True)
        self.assertEqual(len(t.s["results"]),1)
        self.sample.write_bytes(b"changed")
        run_segment(t,segment(t),self.ctx(self.sample),"123",approved=True)
        self.assertEqual(t.s["results"][-1]["status"],"failed")
        self.assertFalse(list(self.root.glob("ICT-*")))

    def test_version_review_is_local(self):
        second = self.root/"另一个目录"/self.sample.name
        second.parent.mkdir()
        second.write_text("第二章\n实验目的\n实验结果\n实验结论",encoding="utf8")
        t = self.create(DIFF)
        t.plan(propose(t))
        t.perform(Context(self.root,root=self.root))
        t.perform(self.ctx(self.sample,second))
        self.assertEqual(t.s["state"],"verify",t.private)
        self.assertIn("第二章",t.review_detail)
        self.assertIn("建议优先检查 "+str(second),t.review_detail)
        self.assertNotIn("第二章",json.dumps(self.db.load(t.s["id"]),ensure_ascii=False))
        t.reconcile(True,"本人已核对版本")
        t.decide(dict(action="finish",answer="已核对",evidence=[1,2]))
        self.assertEqual(t.s["state"],"done")

    def test_zip_has_real_content_and_checks_required_items(self):
        for need, status in [("报告 源码","failed"), ("报告","ok"), (",","failed")]:
            t = self.create(PACK)
            t.plan(propose(t))
            t.perform(self.ctx(self.sample,text=need))
            row = t.s["results"][0]
            self.assertEqual(row["status"],status,t.private)
            if status=="ok":
                path, = verified_files(row["receipt"])
                with ZipFile(path) as z:
                    self.assertEqual(z.read(self.sample.name),self.sample.read_bytes())

    def test_conflicts_and_route(self):
        for goal in (REPORT+"，保留原格式",REPORT+"，另一个上限 3 MiB",REPORT+"，不要压缩"):
            t = self.create(goal)
            self.assertTrue(parse(t.s).questions)
            self.assertFalse(propose(t))
        t = self.create(REPORT+"，并加水印")
        t.change("studio",route="auto")
        with patch.dict(os.environ,ICT_PLANNER="direct"):
            self.assertEqual(route(t),"direct")
            t.note("不要联网")
            self.assertEqual(route(t),"offline")

    def test_local_names_and_extensions(self):
        for name in ("../bad","a.exe","NUL","abc/123","..."):
            t = self.create("用学号命名")
            t.plan(propose(t))
            t.perform(self.ctx(self.sample,text=name))
            self.assertEqual(t.s["results"][0]["status"],"failed")
        self.assertFalse(list(self.root.glob("ICT-*")))

    def test_branch_and_unsafe_batch(self):
        t = self.create("备份")
        t.plan([step("backup"),step("restore",source=1)])
        t.change("studio",branch={"when":"error","tool":"recover"})
        with self.assertRaises(ValueError):
            segment(t)
        t = self.create("独立任务")
        t.plan([step("backup"),step("restore")])
        with self.assertRaises(ValueError):
            segment(t)

    def test_resume_without_candidates(self):
        t = self.search()
        opened = Session(self.db,self.catalog,self.db.load(t.s["id"]))
        self.assertTrue(opened.expired_searches())
        opened.refresh_searches()
        self.assertEqual([i["source"] for i in opened.s["queue"]],[0,2,3,4])
        self.assertEqual(propose(opened),[
            {**item,"why":orig["why"]} for item,orig in zip(opened.s["queue"],propose(self.create()))])


    def test_search_only_result_is_not_backup(self):
        t = self.create("查找实验报告再备份")
        t.plan([step("find",{"keyword":"实验报告"})])
        t.perform(Context(self.root,root=self.root))
        t.decide(dict(action="finish",answer="备份已完成",evidence=[1]))
        self.assertEqual(t.s["state"],"ask")
        self.assertIn("候选",t.s["question"])
        t.note("继续核对")
        t.plan(propose(t))
        self.assertEqual(t.s["queue"][0]["source"],1)
        t.perform(self.ctx(self.sample))
        t.decide(dict(action="finish",answer="已备份",evidence=[1,2]))
        self.assertEqual(t.s["state"],"done")

    def test_local_acceptance_and_unknown_clause(self):
        from src.assistant.panel import TaskCenter
        from src.desk.objectives import local_evidence
        t = self.search(compact=True)
        run_segment(t,segment(t),self.ctx(self.sample),"123",approved=True)
        screen = Mock()
        screen.require.return_value = t
        with patch("src.assistant.panel.confirm",side_effect=[True,False,True,True]):
            TaskCenter.assess(screen)
            self.assertEqual(t.s["state"],"ready")
            TaskCenter.assess(screen)
            self.assertEqual(t.s["state"],"done")
        self.assertEqual(t.s["refs"],[1,2,3])
        t = self.create("报告转为 PDF，顺便制作思维导图")
        self.assertTrue(parse(t.s).review)
        t.plan(propose(t))
        t.perform(self.ctx(self.sample))
        self.assertEqual(local_evidence(t.s),[])
        t.decide(dict(action="finish",answer="完成",evidence=[1]))
        self.assertEqual(t.s["state"],"ask")

    def test_retry_reuses_verified_pdf_with_new_size(self):
        t = self.search()
        t.perform(self.ctx(self.sample))
        t.note("改成 1 KiB")
        t.plan(propose(t))
        self.assertEqual(t.s["queue"][0]["source"],2)
        t.perform(self.ctx())
        self.assertEqual(t.s["results"][-1]["status"],"failed")
        t.note("改成 1 MB")
        items = propose(t)
        self.assertEqual([p["source"] for p in items],[2,4])
        t.plan(items)
        run_segment(t,segment(t),self.ctx(),"123",approved=True)
        t.decide(dict(action="finish",answer="完成",evidence=[1,2,4,5]))
        self.assertEqual(t.s["state"],"done",t.s["question"])

    def test_project_requires_both_handoffs(self):
        t = self.create("继续华为项目，恢复工作现场")
        t.plan(propose(t))
        t.handoff(lambda key: None)
        t.reconcile(True,"已核对项目")
        t.note("继续")
        t.decide(dict(action="finish",answer="完成",evidence=[1]))
        self.assertEqual(t.s["state"],"ask")
        self.assertEqual([s["tool"] for s in propose(t)],["checkpoint"])
