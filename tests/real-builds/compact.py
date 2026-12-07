#!/usr/bin/env python3
"""Losslessly compact completed interpreter captures; never discard evidence."""
import argparse
import fcntl
import gzip
from pathlib import Path
from godbolt_cc import compact_request

HERE=Path(__file__).resolve().parent


def compact(version,artifacts=False):
    root=HERE/'cache-interpreters'/('cm68kg'+version.replace('.','')+'0')
    saved=0
    for cache in sorted(root.iterdir()):
        if not cache.is_dir():continue
        with (cache/'.lock').open('w') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            before=sum(p.stat().st_size for p in cache.iterdir() if p.is_file())
            compact_request(cache)
            # An interrupted curl has no successful packed response. Preserve
            # its exact partial bytes separately, never promote it to a cache hit.
            partial=cache/'response.json'
            if partial.exists() and not (cache/'response.json.gz').exists():
                (cache/'partial-response.json.gz').write_bytes(gzip.compress(partial.read_bytes(),mtime=0))
                partial.unlink()
            if artifacts:
                for name in ['original.s','final.rtl','preprocessed.i']:
                    path=cache/name
                    if path.exists():
                        (cache/(name+'.gz')).write_bytes(gzip.compress(path.read_bytes(),mtime=0));path.unlink()
            saved+=before-sum(p.stat().st_size for p in cache.iterdir() if p.is_file())
    return saved


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--versions',nargs='+',required=True,help='completed/inactive compiler versions only')
    parser.add_argument('--artifacts',action='store_true',help='also losslessly compress standalone assembly/RTL/preprocessor diagnostics')
    args=parser.parse_args()
    for version in args.versions:print(version,'bytes saved',compact(version,args.artifacts))
