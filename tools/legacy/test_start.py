from pathlib import Path
from unicorn import *
from unicorn.arm_const import *
import sys
sys.path.insert(0,'/home/opencode/Projects/ax1000-escape/scripts')
import trace_usb_lifecycle as L
img=L.load_image(Path('/home/opencode/Projects/ax1000-escape/research/decoded/LSO1272/main_16.bin'))
uc=L.new_core(img)
REC=0xD50000; SCDM=0xD60000
L.arm_ret(uc,0xDAC18,0)  # AA start body
for a in (0xB7CE5C,):
    L.write_words(uc,a,SCDM)
uc.mem_write(REC,bytes(0x40)); L.write_words(uc,REC+0x18,3)
uc.mem_write(SCDM,bytes(0x200))
L.write_words(uc,SCDM+0x5C,1)
L.write_words(uc,SCDM+0x38,1)
seen=[]
for a in (0x4C6C0,0xE47DC,0xDAC18,0xD64F4,0xE0840):
    uc.hook_add(UC_HOOK_CODE,lambda c,a_,s,u:(seen.append((hex(a_),c.reg_read(UC_ARM_REG_R0),c.reg_read(UC_ARM_REG_R1))) if a_ in (0x4C6C0,0xE47DC,0xDAC18,0xE482C,0xE4830,0xE4834,0xE4838,0xE4884,0xE4904) else None))
try:
    r=L.call(uc,0x274A|1,REC,4,REC,0,count=100000)
    print('ret',hex(r),'seen',seen)
except SystemExit as e: print('ERR',e,'seen',seen)
