"""Reconstruct the measured cumulative implementations from source fixtures."""
from pathlib import Path
import shutil
import subprocess

STAGES = ['1-assembly', '2-elf', '3-got', '4-scorer', '5-render-elf', '6-cleanup-scans', '7-provider', '8-cluster', '9-refine']
STEPS = Path(__file__).resolve().parent/'steps'


def apply(folder, number, reverse=False):
    command = ['patch', '--batch', '--silent', '-p1', '-d', str(folder)]
    if reverse:
        command.append('-R')
    subprocess.run(command, input=(STEPS/f'{number}.patch').read_bytes(), check=True)


def prepare(work, output):
    """Input tools are the final implementation; freeze the baseline first."""
    tools = work/'tools'
    for number in range(len(STAGES), 0, -1):
        apply(tools, number, reverse=True)
    previous = tools
    for number, name in enumerate(STAGES, 1):
        target = output/name
        shutil.copytree(previous, target, ignore=shutil.ignore_patterns('__pycache__', '*.orig', '*.rej'))
        apply(target, number)
        previous = target
