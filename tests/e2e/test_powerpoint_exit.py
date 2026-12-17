"""Bounded process-identity waits; these are guard tests, not PowerPoint host acceptance."""
import importlib.util
import os
from pathlib import Path
import subprocess
import unittest

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('owned_powerpoint_wait',ROOT/'scripts/preview/powerpoint.py');worker=importlib.util.module_from_spec(spec);spec.loader.exec_module(worker)

class ExitIdentity(unittest.TestCase):
    def run_ps(self,script):return subprocess.run(['powershell','-NoProfile','-Command',script],capture_output=True,timeout=5)

    def test_real_foreign_process_is_not_waited_on(self):
        result=self.run_ps(worker.exit_wait_command(os.getpid(),0));self.assertEqual(result.returncode,0);self.assertIn(b'pid_reused',result.stdout)

    def test_missing_process_does_not_fail(self):
        result=self.run_ps(worker.exit_wait_command(2147483647,0));self.assertEqual(result.returncode,0);self.assertIn(b'original_process_gone',result.stdout)

    def test_same_name_different_start_time_is_not_waited_on(self):
        fake="function Get-Process { param($Id,$ErrorAction) $p=[pscustomobject]@{Id=$Id;ProcessName='POWERPNT';StartTime=[datetime]'2020-01-01';MainWindowHandle=0}; $p | Add-Member ScriptMethod WaitForExit { throw 'must not wait for a recycled process' }; return $p }; "
        result=self.run_ps(fake+worker.exit_wait_command(100,1));self.assertEqual(result.returncode,0);self.assertIn(b'pid_reused',result.stdout)

    def test_matching_worker_has_a_bounded_sixty_second_grace_period(self):
        fake="function Get-Process { param($Id,$ErrorAction) $p=[pscustomobject]@{Id=$Id;ProcessName='POWERPNT';StartTime=[datetime]'2020-01-01';MainWindowHandle=0}; $p | Add-Member ScriptMethod WaitForExit { param($milliseconds) if ($milliseconds -ne 60000) { throw 'incorrect exit wait bound' }; return $true }; return $p }; "
        result=self.run_ps(fake+worker.exit_wait_command(100));self.assertEqual(result.returncode,0);self.assertIn(b'original_process_exited',result.stdout)

if __name__=='__main__':unittest.main()
