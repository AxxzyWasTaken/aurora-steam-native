# SPDX-License-Identifier: MIT
"""CPU failure evidence and actual private-file publication, no GPU/process mock."""
import importlib.util,json,os,stat,tempfile,unittest,subprocess
from pathlib import Path
spec=importlib.util.spec_from_file_location('prepare',Path(__file__).parents[1]/'libexec/steamui-headless-prepare.py')
prepare=importlib.util.module_from_spec(spec);spec.loader.exec_module(prepare)
class Receipt(unittest.TestCase):
    def test_restored_failed_stopped_or_expired_work_cannot_pass(self):
        good={'pass':True,'launch_sender_settled':True,'normal_exit':True,'physical_state_unchanged':True,'taint_unchanged':True,'protective_services_active':True,'kernel_errors_absent':True,'ui_launch_attempted':True,'ui_restoration_complete':True}
        self.assertTrue(prepare.final_grade(good))
        for reason in ('UI rc2','cooperative stop','watchdog expiry'):
            receipt=dict(good)
            prepare.record_failure(receipt,RuntimeError(reason))
            self.assertTrue(prepare.compositor_may_close(receipt))
            self.assertFalse(prepare.final_grade(receipt))
            self.assertFalse(receipt['pass'])

    def test_incomplete_ui_cannot_close_compositor(self):
        self.assertTrue(prepare.compositor_may_close({}))
        self.assertFalse(prepare.compositor_may_close({'ui_launch_attempted':True}))
        self.assertFalse(prepare.compositor_may_close({'ui_launch_attempted':True,'ui_restoration_complete':False}))
        self.assertTrue(prepare.compositor_may_close({'ui_launch_attempted':True,'ui_restoration_complete':True}))

    def test_sway_shell_callback_reaches_candidate_collector(self):
        profile=Path('/var/tmp/steamui/headless-'+'a'*16+'/env.json')
        line=prepare.startup_config(profile).splitlines()[-1]
        command=line.removeprefix('exec ')
        import shlex
        parsed=shlex.split(command)
        self.assertEqual(parsed[:3],['/usr/bin/python3','-I','-c'])
        self.assertEqual(parsed[3],prepare.CANDIDATE_CODE)
        with tempfile.TemporaryDirectory() as directory:
            target=Path(directory)/'candidate.json'
            result=subprocess.run(['/bin/sh','-c',command.replace(str(profile.with_name('candidate.json')),str(target))],capture_output=True,text=True,timeout=2)
            self.assertEqual(result.returncode,0)
            self.assertEqual(target.stat().st_mode&0o777,0o600)
            self.assertIn('WAYLAND_DISPLAY',json.loads(target.read_text()))
    def test_failed_postcheck_keeps_failure_and_allows_later_evidence(self):
        receipt={'pass':True,'unit':'owned','normal_exit':True}
        def fail():raise RuntimeError('private diagnostic')
        prepare.postcheck(receipt,'physical_state_unchanged',fail)
        prepare.postcheck(receipt,'kernel_errors_absent',lambda:True)
        self.assertFalse(receipt['pass']);self.assertFalse(receipt['physical_state_unchanged'])
        self.assertEqual(receipt['physical_state_unchanged_error'],'RuntimeError')
        self.assertTrue(receipt['kernel_errors_absent']);self.assertEqual(receipt['unit'],'owned')
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'receipt.json';prepare.save_receipt(path,receipt)
            self.assertEqual(json.loads(path.read_text()),receipt)
            self.assertEqual(path.stat().st_mode&0o777,0o600)
            receipt['cleanup_error']='retained';prepare.save_receipt(path,receipt)
            self.assertEqual(json.loads(path.read_text()),receipt)
            self.assertEqual(list(Path(directory).iterdir()),[path])
    def test_kernel_error_match_ignores_hostname_prefix(self):
        self.assertFalse(prepare.is_kernel_error('Dec 07 08:00:00 aurora-fedora kernel: iwlwifi 0000:01:00.0: failed to load optional config'))
        self.assertTrue(prepare.is_kernel_error('Dec 07 08:00:00 aurora-fedora kernel: aurora 404000000.gpu: GPU fault'))
        self.assertTrue(prepare.is_kernel_error('Dec 07 08:00:00 host kernel: asahi 404000000.gpu: GPU fault'))
        self.assertTrue(prepare.is_kernel_error('Dec 07 08:00:00 host kernel: WARNING: CPU: 0 PID: 1'))

    def test_prepare_private_dir_writes_config_before_directory_handoff(self):
        profile=Path('/var/tmp/steamui/headless-'+'b'*16+'/env.json')
        expected_text=prepare.startup_config(profile)
        me=os.geteuid()
        with tempfile.TemporaryDirectory() as root:
            private=Path(root)/'headless-bbbbbbbbbbbbbbbb'
            events=[]
            def record_chown(fd,uid,gid):
                st=os.fstat(fd)
                kind='dir' if stat.S_ISDIR(st.st_mode) else 'reg' if stat.S_ISREG(st.st_mode) else 'other'
                events.append((kind,st.st_mode&0o777,uid,gid,(private/'sway.conf').read_text(encoding='utf-8')))
            config=prepare.prepare_private_dir(private,expected_text,uid=1000,chown=record_chown,expected_owner=me)
            self.assertEqual(config,private/'sway.conf')
            self.assertEqual(config.read_text(encoding='utf-8'),expected_text)
            self.assertEqual(private.stat().st_mode&0o777,0o700)
            self.assertEqual(config.stat().st_mode&0o777,0o600)
            self.assertEqual(events,[
                ('reg',0o600,1000,1000,expected_text),
                ('dir',0o700,1000,1000,expected_text),
            ])
            victim=Path(root)/'victim'
            victim.write_text('keep',encoding='utf-8')
            symlink_dir=Path(root)/'headless-symlink'
            symlink_dir.symlink_to(victim)
            with self.assertRaises(FileExistsError):
                prepare.prepare_private_dir(symlink_dir,expected_text,uid=1000,chown=record_chown,expected_owner=me)
            self.assertEqual(victim.read_text(encoding='utf-8'),'keep')

    def test_write_private_config_refuses_planted_symlink(self):
        with tempfile.TemporaryDirectory() as root:
            private=Path(root)/'private'
            private.mkdir(mode=0o700)
            victim=Path(root)/'victim'
            victim.write_text('original-secret',encoding='utf-8')
            victim.chmod(0o640)
            (private/'sway.conf').symlink_to(victim)
            chown_calls=[]
            dir_fd=os.open(private,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
            try:
                with self.assertRaises(FileExistsError):
                    prepare.write_private_config(dir_fd,'sway.conf','overwritten',uid=1000,chown=lambda *a:chown_calls.append(a))
                with self.assertRaises(RuntimeError):
                    prepare.write_private_config(dir_fd,'../escape','overwritten',uid=1000,chown=lambda *a:chown_calls.append(a))
            finally:
                os.close(dir_fd)
            self.assertEqual(chown_calls,[])
            self.assertEqual(victim.read_text(encoding='utf-8'),'original-secret')
            self.assertEqual(victim.stat().st_mode&0o777,0o640)

    def test_read_private_file_rejects_symlink_fifo_oversize_and_metadata(self):
        me=os.geteuid()
        with tempfile.TemporaryDirectory() as root:
            private=Path(root)/'private'
            private.mkdir(mode=0o700)
            (private/'frame.png').write_bytes(b'\x89PNG\r\n\x1a\nhello')
            self.assertEqual(prepare.read_private_file(private,'frame.png',uid=me),b'\x89PNG\r\n\x1a\nhello')
            secret=Path(root)/'secret'
            secret.write_bytes(b'do-not-read')
            (private/'link.png').symlink_to(secret)
            with self.assertRaises(OSError):
                prepare.read_private_file(private,'link.png',uid=me)
            dir_link=Path(root)/'private-link'
            dir_link.symlink_to(private)
            with self.assertRaises(OSError):
                prepare.read_private_file(dir_link,'frame.png',uid=me)
            fifo=private/'fifo.png'
            os.mkfifo(fifo,0o600)
            with self.assertRaises(RuntimeError):
                prepare.read_private_file(private,'fifo.png',uid=me)
            with self.assertRaises(RuntimeError):
                prepare.read_private_file(private,'frame.png',uid=me,max_bytes=4)
            with self.assertRaises(RuntimeError):
                prepare.read_private_file(private,'frame.png',uid=me+1)
            with self.assertRaises(RuntimeError):
                prepare.read_private_file(private,'../secret',uid=me)
            private.chmod(0o755)
            with self.assertRaises(RuntimeError):
                prepare.read_private_file(private,'frame.png',uid=me)

    def test_write_evidence_file_is_exclusive_0600_and_nofollow(self):
        with tempfile.TemporaryDirectory() as root:
            evidence=Path(root)/'evidence'
            evidence.mkdir(mode=0o700)
            out_bin=evidence/'frame.png'
            prepare.write_evidence_file(out_bin,b'\x89PNG')
            self.assertEqual(out_bin.read_bytes(),b'\x89PNG')
            self.assertEqual(out_bin.stat().st_mode&0o777,0o600)
            out_txt=evidence/'kernel.private.log'
            prepare.write_evidence_file(out_txt,'clean\n')
            self.assertEqual(out_txt.read_text(encoding='utf-8'),'clean\n')
            self.assertEqual(out_txt.stat().st_mode&0o777,0o600)
            victim=Path(root)/'victim'
            victim.write_text('keep',encoding='utf-8')
            (evidence/'planted').symlink_to(victim)
            with self.assertRaises(FileExistsError):
                prepare.write_evidence_file(evidence/'planted',b'overwrite')
            self.assertEqual(victim.read_text(encoding='utf-8'),'keep')
if __name__=='__main__':unittest.main()
