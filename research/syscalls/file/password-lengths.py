#!/usr/bin/env python3
"""Exercise FileAccessPassword boundaries on all inventoried ROMs in fresh state."""
from rom_probe import run

if __name__ == "__main__":
    run("password-lengths", "PASS password lengths complete")
