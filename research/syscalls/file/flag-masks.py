#!/usr/bin/env python3
"""Exercise FileUpdateFlags/FileTestFlags on all inventoried ROMs in fresh state."""
from rom_probe import run

if __name__ == "__main__":
    run("flag-masks", "PASS flag masks complete")
