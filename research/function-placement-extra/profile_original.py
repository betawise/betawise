"""Invocation-only profiling for the original-search replay; no layout hints."""
import functools
import os
from pathlib import Path
import resource
import sys
import time
ROOT = Path(__file__).resolve().parents[2]
TOOLS = Path(os.environ.get('SECTION_ORDER_TOOLS', ROOT/'tools')).resolve()
sys.path.insert(0, str(TOOLS))
import relative_calls as adapter
import object_order
import order_solver
import pc_islands
adapter.REGISTRY = ROOT/'.relative-calls'
if snapshot := os.environ.get('SECTION_ORDER_SDK'):
    adapter.ROOT = Path(snapshot)


def install_profile():
    """Nested timers report both inclusive and non-overlapping exclusive cost."""
    totals = {}
    stack = []
    def cpu_time():
        children = resource.getrusage(resource.RUSAGE_CHILDREN)
        return time.process_time()+children.ru_utime+children.ru_stime
    def wrap(owner, attribute, category):
        original = getattr(owner, attribute)
        @functools.wraps(original)
        def measured(*args, **kwargs):
            name = category(*args, **kwargs) if callable(category) else category
            if not stack and name != 'package':
                return original(*args, **kwargs)
            frame = [time.perf_counter(), 0.0, cpu_time(), 0.0]
            stack.append(frame)
            try:
                return original(*args, **kwargs)
            finally:
                elapsed = time.perf_counter()-frame[0]
                cpu = cpu_time()-frame[2]
                stack.pop()
                row = totals.setdefault(name, dict(calls=0,inclusive_seconds=0.0,exclusive_seconds=0.0,inclusive_cpu_seconds=0.0,exclusive_cpu_seconds=0.0))
                row['calls'] += 1
                row['inclusive_seconds'] += elapsed
                row['exclusive_seconds'] += elapsed-frame[1]
                row['inclusive_cpu_seconds'] += cpu
                row['exclusive_cpu_seconds'] += cpu-frame[3]
                if stack:
                    stack[-1][1] += elapsed
                    stack[-1][3] += cpu
        setattr(owner,attribute,measured)
    def subprocess_kind(command, *args, **kwargs):
        command = str(command[0])
        return 'subprocess.'+('ld' if command == adapter.LD else 'assembler' if command == adapter.CC else 'archive' if command == adapter.AR else 'objcopy' if command.endswith('objcopy') else 'other')
    wrap(adapter,'package','package')
    wrap(adapter,'linker','adapter')
    wrap(adapter,'compile_record','assemble_records')
    wrap(adapter,'render','render_requests')
    wrap(adapter,'_render_uncached','render_cleanup')
    wrap(adapter.a5_cleanup,'transform','cleanup.a5')
    wrap(adapter.asm_liveness,'transform','cleanup.liveness')
    wrap(adapter.post_cleanup,'transform','cleanup.post')
    wrap(adapter,'run',subprocess_kind)
    wrap(adapter.Image,'__init__','elf_read')
    wrap(object_order,'describe','describe')
    wrap(object_order,'resolution_providers','providers')
    wrap(object_order,'generate_script','script')
    wrap(order_solver,'choose','ordering')
    import full_search
    if hasattr(full_search,'choose'):wrap(full_search,'choose','full_search')
    if hasattr(full_search,'search'):wrap(full_search,'search','original_search')
    if hasattr(full_search,'optimize'):wrap(full_search,'optimize','original_full')
    wrap(order_solver,'evaluate','layout_requests')
    wrap(order_solver,'_evaluate','exact_order_evaluation')
    wrap(order_solver,'project','projection')
    wrap(pc_islands,'plan','island_plan')
    wrap(pc_islands,'_network_candidates','island_networks')
    wrap(pc_islands,'_prune_ranges','island_pruning')
    wrap(pc_islands,'validate','island_validation')
    return totals
