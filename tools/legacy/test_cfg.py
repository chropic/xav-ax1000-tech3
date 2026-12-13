from pathlib import Path
from unicorn import *
from unicorn.arm_const import *
IMG=Path('/home/opencode/Projects/ax1000-escape/research/decoded/LSO1272/main_16.bin').read_bytes()
PORT=0xD10000; CFG=0xD20000; RET=0xFFF000; STACK=0xF80000
def w(uc,a,*vs): uc.mem_write(a,b''.join(v.to_bytes(4,'big') for v in vs))
uc=Uc(UC_ARCH_ARM,UC_MODE_ARM|UC_MODE_THUMB|UC_MODE_BIG_ENDIAN); uc.mem_map(0,0x1000000); uc.mem_write(0,IMG+bytes(0x1000000-len(IMG)))
uc.mem_write(RET,(0xEAFFFFFE).to_bytes(4,'big'))
# config: 9-byte header, then interface 0, then endpoint 0
cfg=bytes.fromhex('090220000101008032')+bytes.fromhex('0904000000ff ff00'.replace(' ','')) # interface 0, 0 endpoints, class ff/ff
uc.mem_write(CFG,cfg)
# config buffer pointer at port+0xC is not needed by 0x77072; r1 is the buffer
uc.reg_write(UC_ARM_REG_R0,PORT); uc.reg_write(UC_ARM_REG_R1,CFG); uc.reg_write(UC_ARM_REG_R2,0); uc.reg_write(UC_ARM_REG_R3,0)
uc.reg_write(UC_ARM_REG_SP,STACK); uc.reg_write(UC_ARM_REG_LR,RET)
calls=[]
uc.hook_add(UC_HOOK_CODE,lambda c,a,s,u: calls.append(hex(a)) if a in (0x77072,0x77128) else None)
try: uc.emu_start(0x77072|1,RET,count=50000)
except UcError as e: print('ERR',e,hex(uc.reg_read(UC_ARM_REG_PC)))
print('ret',hex(uc.reg_read(UC_ARM_REG_R0)))
print('port10',hex(int.from_bytes(uc.mem_read(PORT+0x10,4),'big')))
print('ifd',hex(CFG+9),'calls',calls)
