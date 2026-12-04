#!/usr/bin/env python3
"""Exercise retained file-state output addresses on all inventoried ROMs."""
from rom_probe import run

if __name__ == '__main__':
    run('bind-state', 'PASS bind state complete')
