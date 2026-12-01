"""Safety boundaries and executable equivalence for expanded RTL opportunities."""
import os,sys,subprocess,tempfile,unittest,json
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'tools'))
import compiler_records,relative_calls as adapter,call_flow


def source(gap='\tmove.l %a2,%a0\n\tmove.l #9,-(%sp)', call='\tjsr (%a0)'):
 return '.text\n.type probe,@function\n.globl probe\nprobe:\n\tmove.l %a2,-(%sp)\n\tmove.l target@GOT(%a5),%a2\n'+gap+'\n'+call+'\n\taddq.l #4,%sp\n\tmove.l (%sp)+,%a2\n\trts\n.size probe,.-probe\n'

def hints(text,after=0,usage=0):
 return {i:dict(call=True,after=after,call_usage=usage)for i,l in enumerate(text.splitlines())if 'jsr'in l or 'jmp'in l}


class Calls(unittest.TestCase):
 def test_copy_and_argument_setup(self):
  text=source();record=compiler_records.make_record(text,Path('/tmp/flow.o'),hints(text))
  site=next(s for s in record['sites']if s.get('call_proof'))
  self.assertEqual(site['call_aliases'],['%a0','%a2']);self.assertEqual(site['call_saved'],4)
  self.assertEqual(site['call_gap'],['\tmove.l #9,-(%sp)'])
  rewritten=adapter.render(record,set(),{site['label']})
  self.assertNotIn('move.l %a2,%a0',rewritten);self.assertIn('bsr.w target',rewritten)
  fallback=adapter.render(record,{site['label']})
  self.assertIn('move.l target@GOT(%a5),%a2',fallback);self.assertIn('jsr (%a0)',fallback)
 def test_reject_live_argument_opaque_and_control_flow(self):
  for kwargs in [dict(after=1<<8),dict(usage=1<<10)]:
   text=source();self.assertFalse(call_flow.candidates(text,hints(text,**kwargs)))
  for gap in ['\tmove.l %a2,%d0','\tbra .Ljoin\n.Ljoin:', '\tjsr other', '\tmove.l other@GOT(%a5),%a0', '#APP\n\tnop\n#NO_APP']:
   text=source(gap);self.assertFalse([m for m in call_flow.candidates(text,hints(text))if m.target=='target'],gap)
  text=source();self.assertFalse(call_flow.candidates(text,{}))
 def test_qemu_call_copy_stack_flags_and_preserved_register(self):
  text=source()
  with tempfile.TemporaryDirectory()as td,patch.dict(os.environ,{'OS3K_A5_CLEANUP':'0'}):
   root=Path(td);record=compiler_records.make_record(text,root/'probe.o',hints(text));labels={s['label']for s in record['sites']}
   self.assertEqual(len(labels),1)
   driver='.text\n.globl _start\n_start:\n lea stack+1024,%sp\n lea 0x80000000,%a5\n lea report,%a4\n move.l #12345,%a2\n'
   for flags in range(32):
    driver+=f' move.w #{flags},%ccr\n jsr probe\n move.w %sr,%d1\n and.l #31,%d1\n move.l %d0,(%a4)+\n move.l %sp,(%a4)+\n move.l %d1,(%a4)+\n move.l %a2,(%a4)+\n'
   driver+=' moveq #4,%d0\n moveq #1,%d1\n move.l #report,%d2\n move.l #512,%d3\n trap #0\n moveq #1,%d0\n moveq #0,%d1\n trap #0\n.globl target\ntarget:\n move.l 4(%sp),%d0\n addq.l #1,%d0\n rts\n.data\nreport: .space 512\nstack: .space 1024\n'
   (root/'driver.s').write_text(driver);(root/'layout.lds').write_text('ENTRY(_start)\nSECTIONS { .text 0x10000 : { *(.text*) } .got 0x80000000 : { *(.got*) } .data 0x80001000 : { *(.data*) } }\n')
   subprocess.run([adapter.CC,'-m68000','-c',root/'driver.s','-o',root/'driver.o'],check=True)
   outputs=[]
   for mode,disabled in [('original',labels),('converted',set())]:
    obj=root/(mode+'.o');result=adapter.compile_record(record,obj,disabled);self.assertEqual(result.returncode,0,result.stderr)
    elf=root/(mode+'.elf');subprocess.run([adapter.LD,'-T',root/'layout.lds',root/'driver.o',obj,'-o',elf],check=True)
    outputs.append(subprocess.check_output(['qemu-m68k','-cpu','m68000',elf]))
   self.assertEqual(len(outputs[0]),512);self.assertEqual(outputs[0],outputs[1])


class Switches(unittest.TestCase):
 def fixture(self):
  # Two entries share their target deliberately; every emitted word matters.
  dump=';; Function switcher (switcher)\n;; exit block uses 0 [%d0] 15 [%sp]\n'
  dump+='(jump_insn 1 0 2 (parallel [(set (pc) (plus:SI (pc) (sign_extend:SI (reg:HI 0)))) (use (label_ref 2))]) 1 {*tablejump_pcrel_hi} (nil))\n'
  dump+='(code_label 2 1 3 10 (nil))\n(jump_table_data 3 2 4 (addr_diff_vec:HI (label_ref 2) [(label_ref 5) (label_ref 7) (label_ref 5)] (const_int 0) (const_int 0)))\n'
  dump+='(barrier 4 3 5)\n(code_label 5 4 6 11 (nil))\n(insn 6 5 7 (set (reg:SI 0) (mem:SI (reg:SI 8))) (nil))\n'
  dump+='(jump_insn 8 6 7 (return) (nil))\n(code_label 7 8 9 12 (nil))\n(insn 9 7 10 (set (reg:SI 0) (mem:SI (reg:SI 9))) (nil))\n(jump_insn 10 9 0 (return) (nil))\n'
  assembly='.text\n.type switcher,@function\nswitcher:\n\tjmp %pc@(2,%d0:w)\n\t.balignw 2,0x284c\n.L10:\n\t.word .L11-.L10\n\t.word .L12-.L10\n\t.word .L11-.L10\n.L11:\n\tmove.l (%a0),%d0\n\trts\n.L12:\n\tmove.l (%a1),%d0\n\trts\n.size switcher,.-switcher\n'
  mapping={3:('switcher',1),10:('switcher',6),11:('switcher',8),13:('switcher',9),14:('switcher',10)}
  return dump,assembly,mapping
 def test_complete_successors_and_exact_emitted_table(self):
  import rtl_hints as rtl
  dump,assembly,mapping=self.fixture();nodes=rtl.parse_function(dump.split('\n',1)[1]);ordered=list(nodes)
  self.assertEqual([ordered[i]for i in nodes[1]['succ']],[5,7])
  self.assertEqual(nodes[1]['after'] & ((1<<8)|(1<<9)),(1<<8)|(1<<9))
  hints,stats=rtl.analyze(dump,assembly,mapping);self.assertEqual(stats['rejected'],{});self.assertIn(3,hints)
  for changed in [assembly.replace('.word .L12-.L10','.word .L11-.L10'),assembly.replace('.word .L12-.L10',''),assembly.replace('2,%d0:w','4,%d0:w')]:
   hints,stats=rtl.analyze(dump,changed,mapping);self.assertFalse(hints);self.assertEqual(stats['rejected']['switcher'],'assembly-table-mismatch')
 def test_missing_and_non_label_table_targets_fail_closed(self):
  import rtl_hints as rtl
  dump,_,_=self.fixture()
  for changed in [dump.replace('(label_ref 7)','(label_ref 999)'),dump.replace('(label_ref 7)','(reg:SI 0)'),dump.replace('(label_ref 7)','(label_ref 2)')]:
   with self.assertRaises(rtl.Unsupported):rtl.parse_function(changed.split('\n',1)[1])

 def test_absolute_table_matches_all_entries(self):
  import rtl_hints as rtl
  dump,assembly,mapping=self.fixture()
  dump=dump.replace('(plus:SI (pc) (sign_extend:SI (reg:HI 0)))','(reg:SI 8)').replace('{*tablejump_pcrel_hi}','{tablejump}')
  dump=dump.replace('(addr_diff_vec:HI (label_ref 2) [(label_ref 5) (label_ref 7) (label_ref 5)] (const_int 0) (const_int 0))','(addr_vec:SI [(label_ref 5) (label_ref 7) (label_ref 5)])')
  assembly=assembly.replace('jmp %pc@(2,%d0:w)','jmp (%a0)').replace('.word .L11-.L10','.long .L11').replace('.word .L12-.L10','.long .L12')
  hints,stats=rtl.analyze(dump,assembly,mapping);self.assertEqual(stats['rejected'],{});self.assertIn(3,hints)
  hints,stats=rtl.analyze(dump,assembly.replace('.long .L12','.long .L11'),mapping);self.assertFalse(hints)


class Groups(unittest.TestCase):
 def test_internal_value_stays_live_until_last_use(self):
  import rtl_hints as rtl
  dump=';; Function group (group)\n;; exit block uses 0 [%d0] 15 [%sp]\n(insn 1 0 2 (parallel [(set (reg:SI 0) (reg:SI 1)) (clobber (reg:SI 8))]) (nil))\n(jump_insn 2 1 0 (return) (nil))\n'
  assembly='\tmove.l %d1,%a0\n\tmove.l %a0,%d0\n\trts\n'
  hints,stats=rtl.analyze(dump,assembly,{0:('group',1),1:('group',1),2:('group',2)})
  self.assertEqual(stats['rejected'],{});self.assertEqual(stats['multi_instruction_groups'],1)
  self.assertTrue(hints[0]['after']&(1<<8));self.assertFalse(hints[1]['after']&(1<<8))
  self.assertNotIn(8,hints[0]['free']);self.assertNotIn(8,hints[1]['free'])
  self.assertEqual(hints[0]['group_flags'],'preserve');self.assertEqual(hints[1]['group_flags'],'write')
 def test_partial_write_requires_original_upper_bits(self):
  import rtl_hints as rtl
  dump=';; Function group (group)\n;; exit block uses 0 [%d0] 15 [%sp]\n(insn 1 0 2 (set (reg:SI 0) (zero_extend:SI (reg:QI 1))) (nil))\n(jump_insn 2 1 0 (return) (nil))\n'
  assembly='\tmoveq #0,%d0\n\tmove.b %d1,%d0\n\trts\n'
  hints,stats=rtl.analyze(dump,assembly,{0:('group',1),1:('group',1),2:('group',2)})
  self.assertEqual(stats['multi_instruction_groups'],1)
  self.assertTrue(hints[1]['before']&1);self.assertFalse(hints[0]['before']&1)
  self.assertEqual(hints[0]['group_size'],2)

 def test_unconditional_rtl_cannot_authorize_conditional_assembly(self):
  import rtl_groups
  node=dict(kind='jump_insn',pattern=['set',['pc'],['label_ref','7']],raw='')
  self.assertIsNone(rtl_groups.effects('jne .L7',node,{7:'.L7'}))
  self.assertEqual(rtl_groups.effects('bra .L7',node,{7:'.L7'}),(0,0,'preserve',True))


if __name__ == '__main__': unittest.main()
