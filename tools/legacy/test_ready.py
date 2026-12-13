from pathlib import Path
from unicorn import *
from unicorn.arm_const import *
IMG=Path('/home/opencode/Projects/ax1000-escape/research/decoded/LSO1272/main_16.bin').read_bytes()
SCDM=0xD20000; REC=0xD30000; DATA=0xD40000; MSG_HANDLE=0xD80000; MSG=0xD90000
RET=0xFFF000; STACK=0xF80000
def w(uc,a,*vs): uc.mem_write(a,b''.join(v.to_bytes(4,'big') for v in vs))
def rw(uc,a): return int.from_bytes(uc.mem_read(a,4),'big')
def arm_ret(uc,a,v): uc.mem_write(a,b'\xe5\x9f\x00\x00\xe1\x2f\xff\x1e'+v.to_bytes(4,'big'))
def tz(uc,a): uc.mem_write(a,b'\x20\x00\x47\x70')
def call(uc,entry,*args,count=200000):
    for reg,v in zip((UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3),args): uc.reg_write(reg,v)
    uc.reg_write(UC_ARM_REG_SP,STACK); uc.reg_write(UC_ARM_REG_LR,RET)
    try: uc.emu_start(entry,RET,count=count)
    except UcError as e: print('ERR',hex(entry),e,hex(uc.reg_read(UC_ARM_REG_PC)))
    return uc.reg_read(UC_ARM_REG_R0)
uc=Uc(UC_ARCH_ARM,UC_MODE_ARM|UC_MODE_THUMB|UC_MODE_BIG_ENDIAN); uc.mem_map(0,0x1000000); uc.mem_write(0,IMG+bytes(0x1000000-len(IMG)))
uc.mem_write(RET,(0xEAFFFFFE).to_bytes(4,'big'))
# stubs
arm_ret(uc,0xE0840,0)          # log
arm_ret(uc,0xD6E28,MSG_HANDLE) # msg alloc -> handle
arm_ret(uc,0x49FB8,0)          # enqueue
arm_ret(uc,0xE0AA4,0)          # strdup
arm_ret(uc,0xE0938,0)          # alloc
arm_ret(uc,0xE4484,0)
arm_ret(uc,0xD6578,0); arm_ret(uc,0xD64F4,0)
tz(uc,0x48DC4); tz(uc,0x7ED4)   # thumb stubs
tz(uc,0x2D9E8)                  # app msg send (record args)
# callbacks/globals
w(uc,0xB1EBCC+0x174,1)         # builder gate
w(uc,0xB1EBCC+0x188,0x274B)    # worker invoke
w(uc,0xB1EBCC+0x1E8,0)
# SCDM singleton and ctx
w(uc,0xB7CE5C,SCDM); w(uc,SCDM+0x24,0); w(uc,SCDM+0x38,REC)
uc.mem_write(REC,bytes(0x40)); w(uc,REC+0x10,DATA)
uc.mem_write(DATA,b'1234567890abcdef1234567890abcdef')
# engine global
w(uc,0xC97094+0x220,SCDM); w(uc,0xC97094+0x21C,0); w(uc,0xC97094+0x214,0)
uc.mem_write(MSG_HANDLE,MSG.to_bytes(4,'big')); uc.mem_write(MSG,bytes(0x60))
msg=[0]
sends=[]
def hook(c,a,s,u):
    if a==0x49FB8: msg[0]=c.reg_read(UC_ARM_REG_R0)
    if a==0x2D9E8: sends.append(tuple(c.reg_read(r) for r in (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3)))
uc.hook_add(UC_HOOK_CODE,hook)
tr=[]
uc.hook_add(UC_HOOK_CODE,lambda c,a,s,u:(tr.append(a) if len(tr)<200 else None))
print('140D84 ret',hex(call(uc,0x140D84)))
print('trace',[hex(x) for x in tr])
print('enqueued handle',hex(msg[0]),'flag',hex(rw(uc,0xC97094+0x21C)))
# inspect message
m=uc.mem_read(MSG,0x40)
print('msg type',hex(rw(uc,MSG)),'event',hex(rw(uc,MSG+0xC)),'tech',hex(rw(uc,MSG+8)))
print('rec @+0x1C:',m[0x1C:0x40].hex())
# run worker case 5 (ready)
call(uc,0x4D4BC,MSG_HANDLE)
print('AA flag +0x14 after ready',hex(rw(uc,0xB190AC+0x14)))
print('sends after ready',[(hex(a),hex(b),hex(c),hex(d)) for a,b,c,d in sends])
# lost path
sends.clear(); uc.mem_write(MSG,bytes(0x60))
print('14069C ret',hex(call(uc,0x14069C)))
print('msg event',hex(rw(uc,MSG+0xC)),'flag 21C',hex(rw(uc,0xC97094+0x21C)))
call(uc,0x4D4BC,MSG_HANDLE)
print('AA flag +0x14 after lost',hex(rw(uc,0xB190AC+0x14)))
print('sends after lost',[(hex(a),hex(b),hex(c),hex(d)) for a,b,c,d in sends])
