from pathlib import Path
from unicorn import *
from unicorn.arm_const import *
IMG=Path('/home/opencode/Projects/ax1000-escape/research/decoded/LSO1272/main_16.bin').read_bytes()
image=bytearray(IMG)+bytearray(0x1000000-len(IMG))
RET=0xBFE000; STACK=0xBFF000; CTX=0x8200; DEV=0x9000; CFG=0x9100; IFD=0x9200
def arm_ret(uc,addr,val):
    uc.mem_write(addr,b'\xe5\x9f\x00\x00\xe1\x2f\xff\x1e'+val.to_bytes(4,'big'))
def thumb_ret(uc,addr,val):
    # ldr r0,[pc,#0] ; bx lr ; pad ; value
    pad=(4-((addr+4)%4))%4
    uc.mem_write(addr,b'\x48\x00\x47\x70'+b'\x00'*pad+val.to_bytes(4,'big'))
def new():
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_BIG_ENDIAN); uc.mem_map(0,0x1000000); uc.mem_write(0,bytes(image))
    uc.mem_write(RET,(0xEAFFFFFE).to_bytes(4,'big')); return uc
def w(uc,a,*vals):
    uc.mem_write(a,b''.join(v.to_bytes(4,'big') for v in vals))
def rw(uc,a): return int.from_bytes(uc.mem_read(a,4),'big')
def call(uc,entry,*args,count=50000):
    for reg,v in zip((UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3),args): uc.reg_write(reg,v)
    uc.reg_write(UC_ARM_REG_LR,RET); uc.reg_write(UC_ARM_REG_SP,STACK)
    try: uc.emu_start(entry,RET,count=count)
    except UcError as e: print('ERR',hex(entry),e,hex(uc.reg_read(UC_ARM_REG_PC)))
    return uc.reg_read(UC_ARM_REG_R0)
def setup(uc):
    arm_ret(uc,0xE0840,0); arm_ret(uc,0x254324,0)
    w(uc,0x40152C,0xFFFFFFFB); call(uc,0x76F6F)
    w(uc,0xB0FBF8,1)   # task state
    w(uc,0xB0FB18,0x51364)
    w(uc,0xB1EFC8,CTX); w(uc,CTX+0x64,0)
    # stub gates
    thumb_ret(uc,0x7909C,0); thumb_ret(uc,0x7E076,0); thumb_ret(uc,0x790F6,0)
    thumb_ret(uc,0x7C02A,0); thumb_ret(uc,0x7D5C0,0); arm_ret(uc,0xE569C,0)
    # platform states
    w(uc,0xB0FBE0,0); w(uc,0xB0FBEC,0)
    # descriptors
    uc.mem_write(DEV+8,bytes.fromhex('18d1'))  # Android vid, not AC05
    uc.mem_write(DEV+10,bytes.fromhex('4ee7'))
    w(uc,CTX+0x8,DEV); w(uc,CTX+0xC,CFG); w(uc,CTX+0x10,IFD); w(uc,CTX+4,1)
    uc.mem_write(CFG,bytes.fromhex('09 02 20 00 01 01 00 80 32'))
    uc.mem_write(IFD,bytes.fromhex('09 04 00 00 02 ff ff 00 00'))
    uc.mem_write(CTX+0x18,bytes(0x88))
    w(uc,CTX+0x1C,IFD)
uc=new(); setup(uc)
seen=[]
trace=[]
def tr(core,addr,size,user):
    trace.append(addr)
    if len(trace)>80: trace.pop(0)
uc.hook_add(UC_HOOK_CODE,tr)
def hook(core,addr,size,user):
    if addr in (0x5116C,0x51284,0x51364,0xE569C):
        seen.append((hex(addr),[core.reg_read(r) for r in (UC_ARM_REG_R0,UC_ARM_REG_R1)]))
uc.hook_add(UC_HOOK_CODE,hook)
print('77AF4 ret',hex(call(uc,0x77AF4|1,CTX)))
print('trace',[hex(x) for x in trace])
print('seen',seen)
print('table',uc.mem_read(0xB6CAE0,0xA0).hex())
# now vary bNumInterfaces=2
uc=new(); setup(uc); uc.mem_write(CFG+4,bytes([2]))
seen.clear(); uc.hook_add(UC_HOOK_CODE,hook)
print('2if 77AF4 ret',hex(call(uc,0x77AF4|1,CTX)))
print('seen',seen)
print('table',uc.mem_read(0xB6CAE0,0xA0).hex())
