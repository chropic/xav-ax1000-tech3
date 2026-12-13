from pathlib import Path
from unicorn import *
from unicorn.arm_const import *
IMG=Path('/home/opencode/Projects/ax1000-escape/research/decoded/LSO1272/main_16.bin').read_bytes()
CTX=0xC10000; DEV=0xC20000; CFG=0xC30000; IFD=0xC40000; ARENA=0xC70000
RET=0xFFF000; STACK=0xF80000
def w(uc,a,*vs): uc.mem_write(a,b''.join(v.to_bytes(4,'big') for v in vs))
def rw(uc,a): return int.from_bytes(uc.mem_read(a,4),'big')
def arm_ret(uc,a,v): uc.mem_write(a,b'\xe5\x9f\x00\x00\xe1\x2f\xff\x1e'+v.to_bytes(4,'big'))
uc=Uc(UC_ARCH_ARM,UC_MODE_ARM|UC_MODE_BIG_ENDIAN); uc.mem_map(0,0x1000000); uc.mem_write(0,IMG+bytes(0x1000000-len(IMG)))
uc.mem_write(RET,(0xEAFFFFFE).to_bytes(4,'big'))
arm_ret(uc,0xE0840,0)
uc.mem_write(0x7770E,bytes.fromhex('2001700820004770'))  # GET_PROTOCOL -> version 1
w(uc,0xB1EFC8,CTX); uc.mem_write(CTX+4,b'\x01')
w(uc,CTX+8,DEV); w(uc,CTX+0xC,CFG); w(uc,CTX+0x10,IFD)
uc.mem_write(DEV,bytes(18)); uc.mem_write(DEV+8,b'\xe8\x04')
uc.mem_write(DEV+10,b'\x11\x22')
uc.mem_write(CFG,bytes.fromhex('090220000101008032'))
uc.mem_write(IFD,bytes.fromhex('0904000002060101 00'.replace(' ','')))
w(uc,0xB7CE60,0,0,0,0,0,0,0,0)
w(uc,0xB6CDD8,ARENA,ARENA+0x10000)
calls=[]
uc.hook_add(UC_HOOK_CODE,lambda c,a,s,u: calls.append((hex(a),c.reg_read(UC_ARM_REG_R0),c.reg_read(UC_ARM_REG_R1),c.reg_read(UC_ARM_REG_R2),c.reg_read(UC_ARM_REG_R3))) if a in (0x5116C,0xE569C,0x7770E) else None)
uc.reg_write(UC_ARM_REG_R0,CTX); uc.reg_write(UC_ARM_REG_SP,STACK); uc.reg_write(UC_ARM_REG_LR,RET)
try: uc.emu_start(0x5116C,RET,count=50000)
except UcError as e: print('ERR',e,hex(uc.reg_read(UC_ARM_REG_PC)))
print('ret',hex(uc.reg_read(UC_ARM_REG_R0)))
print('ctx34',hex(rw(uc,CTX+0x34)),'ctx38',hex(rw(uc,CTX+0x38)))
print('aoap state',hex(rw(uc,0xB7CE68)),'ctx ptr',hex(rw(uc,0xB7CE60)))
for c in calls: print(c)
