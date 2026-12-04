import importlib.util, json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import sqlite3
import sys
import dispatch as d

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.base=Path(self.tmp.name); self.wd=self.base/'project'; self.wd.mkdir()
        self.other=self.base/'other'; self.other.mkdir()
        self.patch=patch.multiple(d,STATE=self.base/'state',CONFIG=self.base/'config.json'); self.patch.start(); self.addCleanup(self.patch.stop)
        self.c=d.db(); self.addCleanup(self.c.close); self.cfg=d.conf()
    def job(self,i='test-one',**kw):
        s={'task_id':i,'agent':'claude','workdir':str(self.wd),'prompt':'Create hello.txt','checks':[{'path':'hello.txt','contains':'hello'}],**kw}
        return d.make_job(self.cfg,s)
    def queue(self,j): d.enqueue(self.c,[j]); return j
    def fake_agent(self,j,status='idle',**kw): return {'pane_id':j['pane_id'],'workspace_id':j['workspace_id'],'status':status,**kw}
    def active(self,**kw):
        j=self.queue(self.job(**kw)); d.record(self.c,j,'submitted',pane_id='w1:p1',workspace_id='w1',started_at=d.stamp(),submitted_at=d.stamp(),baseline={'hello.txt':None},prompt_attempted_at=d.stamp()); return j
    def report(self,j,outcome='success'):
        p=Path(j['result_path']); p.parent.mkdir(parents=True,exist_ok=True); p.write_text(json.dumps({'task_id':j['task_id'],'outcome':outcome,'summary':'test result'})); return p
    def test_duplicate_id(self):
        self.queue(self.job())
        with self.assertRaises(sqlite3.IntegrityError): self.queue(self.job())
        self.assertEqual(len(d.jobs(self.c)),1)
    def test_path_escape(self):
        with self.assertRaises(ValueError): self.job(checks=[{'path':'../escape'}])
    def test_route(self): self.assertEqual(self.job(agent='codex')['session'],'codex-code')
    def test_agent_launch(self):
        j=self.queue(self.job()); commands=[]
        def cli(cfg,session,*args,**kw):
            commands.append(args)
            if args[:2]==('workspace','create'): return {'root_pane':{'pane_id':'w1:p1'},'workspace':{'workspace_id':'w1'}}
            if args[:2]==('agent','get'): return {'agent':self.fake_agent(j)}
            return {}
        with patch.object(d,'cli',side_effect=cli): d.launch(self.c,self.cfg,j)
        self.assertEqual(j['state'],'submitted'); self.assertEqual(sum(x[:2]==('agent','prompt') for x in commands),1)
        self.assertIn('HERDR_DISPATCH_TASK_ID=test-one',commands[0])
    def test_ambiguous_prompt_no_retry(self):
        j=self.queue(self.job())
        def cli(cfg,session,*args,**kw):
            if args[:2]==('workspace','create'): return {'root_pane':{'pane_id':'w1:p1'},'workspace':{'workspace_id':'w1'}}
            if args[:2]==('agent','get'): return {'agent':self.fake_agent(j)}
            if args[:2]==('agent','prompt'): raise TimeoutError('unknown delivery')
            return {}
        with patch.object(d,'cli',side_effect=cli) as mock:
            d.launch(self.c,self.cfg,j); d.schedule(self.c,self.cfg)
        self.assertEqual(j['state'],'needs_inspection'); self.assertEqual(sum(x.args[2:4]==('agent','prompt') for x in mock.call_args_list),1)
    def test_blocked_not_success(self):
        j=self.active(); self.report(j); (self.wd/'hello.txt').write_text('hello')
        with patch.object(d,'agent',return_value=self.fake_agent(j,'blocked')): d.observe(self.c,self.cfg,j)
        self.assertEqual(j['state'],'waiting_input')
    def test_idle_without_report(self):
        j=self.active(); d.record(self.c,j,activity=True)
        with patch.object(d,'agent',return_value=self.fake_agent(j)): d.observe(self.c,self.cfg,j)
        self.assertEqual(j['state'],'needs_review')
    def test_valid_report_verified(self):
        j=self.active(); self.report(j); (self.wd/'hello.txt').write_text('hello')
        with patch.object(d,'agent',return_value=self.fake_agent(j,'done')): d.observe(self.c,self.cfg,j)
        self.assertEqual(j['state'],'succeeded')
    def test_wrong_artifact(self):
        j=self.active(); self.report(j); (self.wd/'hello.txt').write_text('wrong')
        with patch.object(d,'agent',return_value=self.fake_agent(j,'done')): d.observe(self.c,self.cfg,j)
        self.assertEqual(j['state'],'needs_review')
    def test_stale_artifact(self):
        f=self.wd/'hello.txt'; f.write_text('hello'); j=self.active(); d.record(self.c,j,baseline={'hello.txt':f.stat().st_mtime_ns}); self.report(j)
        with patch.object(d,'agent',return_value=self.fake_agent(j,'done')): d.observe(self.c,self.cfg,j)
        self.assertEqual(j['state'],'needs_review')
    def test_failed_worker(self):
        j=self.active(); self.report(j,'failed')
        with patch.object(d,'agent',return_value=self.fake_agent(j,'idle')): d.observe(self.c,self.cfg,j)
        self.assertEqual(j['state'],'failed')
    def test_no_checks(self):
        j=self.active(checks=[]); self.report(j)
        with patch.object(d,'agent',return_value=self.fake_agent(j,'done')): d.observe(self.c,self.cfg,j)
        self.assertEqual(j['state'],'needs_review')
    def test_manual_owner(self):
        j=self.active(); d.record(self.c,j,owner='manual')
        with patch.object(d,'agent') as m: d.observe(self.c,self.cfg,j); m.assert_not_called()
    def test_crash_recovery(self):
        j=self.queue(self.job()); d.record(self.c,j,'submitting')
        with patch.object(d,'launch') as m: d.schedule(self.c,self.cfg); m.assert_not_called()
        self.assertEqual(d.get(self.c,j['task_id'])['state'],'needs_inspection')
    def test_restart_before_prompt(self):
        job=self.queue(self.job()); d.record(self.c,job,'starting',workspace_id='w1',pane_id='w1:p1')
        d.schedule(self.c,self.cfg)
        with patch.object(sys,'argv',['dispatch','continue-start',job['task_id'],'--confirm']), patch.object(d,'db',return_value=self.c), patch.object(d,'emit'), patch.object(d,'agent',return_value=self.fake_agent(job)), patch.object(d,'cli') as send:
            d.main()
            with self.assertRaises(ValueError): d.main()
            self.assertEqual(send.call_count,1)
        self.assertEqual(d.get(self.c,job['task_id'])['state'],'submitted')
    def test_task_and_service_locks_are_independent(self):
        for name in ('scheduler','notification-worker'):
            with d.lock('service.'+name,blocking=False), d.lock(d.valid_id(name),blocking=False):
                with self.assertRaises(BlockingIOError), d.lock(name,blocking=False): pass
    def test_batch_failed_skips(self):
        j=self.queue(self.job()); d.record(self.c,j,'failed'); k=self.job('test-two'); k['previous']=j['task_id']; self.queue(k)
        with patch.object(d,'launch') as m: d.schedule(self.c,self.cfg); m.assert_not_called()
        self.assertEqual(d.get(self.c,k['task_id'])['state'],'skipped')
    def test_batch_success_advances(self):
        j=self.queue(self.job()); d.record(self.c,j,'succeeded'); k=self.job('test-two'); k['previous']=j['task_id']; self.queue(k)
        with patch.object(d,'launch') as m: d.schedule(self.c,self.cfg); self.assertEqual(m.call_args.args[-1]['task_id'],'test-two')
    def test_resource_conflict(self):
        j=self.active(cdp=9224); self.queue(self.job('test-two',workdir=str(self.other),cdp=9224))
        with patch.object(d,'agent',return_value=self.fake_agent(j,'working')),patch.object(d,'launch') as m: d.schedule(self.c,self.cfg); m.assert_not_called()
    def routes(self):
        self.cfg.update(notify_enabled=True,notification_routes={'ops':{'channel':'discord','target':'channel:123','account':'bot1'},'alerts':{'channel':'telegram','target':'-123'}},default_notifications=['ops'])
    def test_outbox(self):
        self.routes(); j=self.queue(self.job()); d.record(self.c,j,'running'); d.record(self.c,j,'running')
        self.assertEqual(self.c.execute('select count(*) from notification_outbox').fetchone()[0],1)
        with patch.object(d.subprocess,'run',return_value=type('P',(),{'returncode':0})()) as m:
            d.notify(self.c,self.cfg)
        self.assertIn('discord',m.call_args.args[0]); self.assertIn('bot1',m.call_args.args[0]); self.assertEqual(self.c.execute('select status from notification_outbox').fetchone()[0],'sent')
    def test_unconfigured_target(self):
        with self.assertRaises(ValueError): self.job(notify=['unknown'])
        with self.assertRaises(ValueError): self.job(target='oc_unknown')
    def test_route_change_quarantines(self):
        self.routes(); j=self.queue(self.job()); d.record(self.c,j,'running')
        self.cfg['notification_routes']['ops']={'channel':'telegram','target':'channel:123'}
        with patch.object(d.subprocess,'run') as m: d.notify(self.c,self.cfg); m.assert_not_called()
        self.assertEqual(self.c.execute('select status from notification_outbox').fetchone()[0],'route_changed')
    def test_multiple_channels(self):
        self.routes(); j=self.queue(self.job(notify=['ops','alerts'])); d.record(self.c,j,'running')
        self.assertEqual(self.c.execute('select count(*) from notification_outbox').fetchone()[0],2)
    def test_notification_disabled_and_none(self):
        self.assertEqual(self.job()['notification_routes'],{})
        self.routes(); self.assertEqual(self.job(notify=['none'])['notification_routes'],{})
        self.cfg['notify_enabled']=False
        with self.assertRaises(ValueError): self.job(notify=['ops'])
    def test_cdp_independent_of_notification(self):
        self.routes(); j=self.job(cdp=9224); k=self.job(cdp=9225)
        self.assertEqual(j['notification_routes'],k['notification_routes'])
    def test_generic_resource_conflict(self):
        j=self.job(resources=['database-write']); k=self.job('test-two',workdir=str(self.other),resources=['database-write'])
        self.assertTrue(d.conflict(j,k))
        self.assertFalse(d.conflict(j,self.job('test-three',workdir=str(self.other),resources=['other-resource'])))
    def test_verifier_success(self):
        self.cfg['verifiers']={'trusted':{'argv':[sys.executable,'-c','pass']}}
        j=self.active(checks=[{'verifier':'trusted'}]); self.report(j)
        with patch.object(d,'agent',return_value=self.fake_agent(j,'done')): d.observe(self.c,self.cfg,j)
        self.assertEqual(j['state'],'succeeded')
    def test_verifier_change(self):
        self.cfg['verifiers']={'trusted':{'argv':[sys.executable,'-c','pass']}}
        j=self.active(checks=[{'verifier':'trusted'}]); self.report(j); self.cfg['verifiers']['trusted']={'argv':[sys.executable,'-c','raise SystemExit(1)']}
        with patch.object(d,'agent',return_value=self.fake_agent(j,'done')): d.observe(self.c,self.cfg,j)
        self.assertEqual(j['state'],'needs_review')
    def test_untrusted_verifier_rejected(self):
        with self.assertRaises(ValueError): self.job(checks=[{'verifier':'unknown'}])
        with self.assertRaises(ValueError): self.job(checks=[{'argv':['/bin/true']}])
    def test_memory_default_off(self):
        j=self.job(); self.assertIsNone(j['memory_scope']); self.assertEqual(d.recent_memory(None),'')
    def test_memory_explicit_scope(self):
        j=self.active(memory_scope='project-a'); self.report(j); (self.wd/'hello.txt').write_text('hello')
        p=Path(j['result_path']); r=json.loads(p.read_text()); r['lessons']='remember A'; p.write_text(json.dumps(r))
        with patch.object(d,'agent',return_value=self.fake_agent(j,'done')): d.observe(self.c,self.cfg,j)
        self.assertIn('remember A',d.recent_memory('project-a')); self.assertEqual(d.recent_memory('project-b'),'')
    def test_pre_prompt_recovery_does_not_resend(self):
        j=self.queue(self.job()); d.record(self.c,j,'starting',pane_id='w1:p1',workspace_id='w1')
        with patch.object(d,'agent',return_value=self.fake_agent(j,'idle')),patch.object(d,'cli') as m:
            d.submit_prompt(self.c,self.cfg,j)
            self.assertEqual(j['state'],'submitted')
            with self.assertRaises(RuntimeError): d.submit_prompt(self.c,self.cfg,j)
            self.assertEqual(m.call_count,1)
    def test_pre_prompt_blocked_not_sent(self):
        j=self.queue(self.job()); d.record(self.c,j,'starting',pane_id='w1:p1',workspace_id='w1')
        with patch.object(d,'agent',return_value=self.fake_agent(j,'blocked')),patch.object(d,'cli') as m:
            with self.assertRaises(RuntimeError): d.submit_prompt(self.c,self.cfg,j)
            m.assert_not_called(); self.assertNotIn('prompt_attempted_at',j)
    def test_agent_name_length(self):
        j=self.job('a'*64); self.assertEqual(len(j['agent_name']),32); self.assertNotEqual(j['agent_name'],d.agent_name('b'*64))
    def test_v1_config_rejected(self):
        d.CONFIG.write_text(json.dumps({'notify_channel':'feishu'}))
        with self.assertRaises(ValueError): d.conf()
    def test_notification_retry(self):
        self.routes(); j=self.queue(self.job()); d.record(self.c,j,'running')
        with patch.object(d.subprocess,'run',return_value=type('P',(),{'returncode':1})()): d.notify(self.c,self.cfg)
        self.assertEqual(self.c.execute('select status,attempts from notification_outbox').fetchone(),('pending',1))
    def test_batch_atomic_duplicate(self):
        self.queue(self.job()); k=self.job('new-id')
        with self.assertRaises(sqlite3.IntegrityError): d.enqueue(self.c,[k,self.job()])
        self.assertEqual(len(d.jobs(self.c)),1)
    def test_bad_report_requires_inspection(self):
        j=self.active(); p=self.report(j); p.write_text('bad json')
        with patch.object(d,'agent',return_value=self.fake_agent(j,'done')):
            for _ in range(3): d.observe(self.c,self.cfg,j)
        self.assertEqual(j['state'],'needs_inspection')
if __name__=='__main__': unittest.main()
