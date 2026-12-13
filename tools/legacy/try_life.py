from pathlib import Path
from unicorn import *
from unicorn.arm_const import *
IMG=Path('/home/opencode/Projects/ax1000-escape/research/decoded/LSO1272/main_16.bin').read_bytes()
image=bytearray(IMG)+bytearray(0xC00000-len(IMG))
RET=0xBFE000; STACK=0xBFF000; CTX=0x8200
def arm_ret(uc,addr,val):
    uc.mem_write(addr,b'\xe5\x9f\x00\x00\xe1\x2f\xff\x1e'+val.to_bytes(4,'big'))
def new():
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_BIG_ENDIAN); uc.mem_map(0,0x1000000); uc.mem_write(0,bytes(image))
    uc.mem_write(RET,(0xEAFFFFFE).to_bytes(4,'big'))
    return uc
def w(uc,a,*vals):
    uc.mem_write(a,b''.join(v.to_bytes(4,'big') for v in vals))
def rw(uc,a): return int.from_bytes(uc.mem_read(a,4),'big')
def call(uc,entry,*args,count=20000):
    for reg,v in zip((UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3),args): uc.reg_write(reg,v)
    uc.reg_write(UC_ARM_REG_LR,RET); uc.reg_write(UC_ARM_REG_SP,STACK)
    try: uc.emu_start(entry,RET,count=count)
    except UcError as e: print('ERR',hex(entry),e,hex(uc.reg_read(UC_ARM_REG_PC)))
    return uc.reg_read(UC_ARM_REG_R0)
uc=new()
arm_ret(uc,0xE0840,0); arm_ret(uc,0x254324,0)
w(uc,0x40152C,0xFFFFFFFB)
print('wipe',hex(call(uc,0x76F6F)))
print('state',hex(rw(uc,0x40152C)))
w(uc,0xB0FBF8,1)
# arena for allocations
w(uc,0xB6CDD8,0x90000); w(uc,0xB6CDDC,0xA0000)
w(uc,0x40153C,0)
print('hub',hex(call(uc,0x78EE8|1)))
print('table:',uc.mem_read(0xB6CAE0,0xA0).hex())
print('audio',hex(call(uc,0x7E01A|1)))
print('table:',uc.mem_read(0xB6CAE0,0xA0).hex())
print('cdc',hex(call(uc,0x7BCC4|1)))
print('table:',uc.mem_read(0xB6CAE0,0xA0).hex())
print('mass',hex(call(uc,0x11F0F0|1)))
tbl=uc.mem_read(0xB6CAE0,0xA0)
print('table:',tbl.hex())
for i in range(10):
    e=tbl[i*16:(i+1)*16]
    if e[:2]!=b'\0\0': print(i,e[:2].hex(),e[4:].hex())
# manager ctx
w(uc,0xB1EFC8,CTX); w(uc,CTX+0x64,0); w(uc,0xB0FB18,0x51364)
print('779BC ret',hex(call(uc,0x779BC|1,CTX)))
tbl=uc.mem_read(0xB6CAE0,0xA0)
print('table after bind:',tbl.hex())
for i in range(10):
    e=tbl[i*16:(i+1)*16]
    if e[:2]==b'\xff\xff': print('FF/FF at',i,e.hex())
