"""Guarded read-only UE layout audit. Does not certify collision/navigation gates."""
import argparse
import subprocess
from pathlib import Path
from final_experiment_control import ROOT,OUTPUT,exclusive_experiment

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--dry-run',action='store_true');args=p.parse_args()
    command=[r'E:\UE\UE_5.8\Engine\Binaries\Win64\UnrealEditor-Cmd.exe',str(ROOT/'DSim.uproject'),
        '-run=pythonscript',f'-script={Path(__file__).with_name("arena_layout_probe.py")}',
        '-unattended','-nullrhi','-nosplash','-log=FinalArenaLayoutAudit.log']
    if args.dry_run:print(subprocess.list2cmdline(command))
    else:
        with exclusive_experiment():
            subprocess.run(command,cwd=ROOT,check=True,timeout=300)
