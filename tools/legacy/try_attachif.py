from pathlib import Path
from unicorn import *
from unicorn.arm_const import *
IMG=Path('/home/opencode/Projects/ax1000-escape/research/decoded/LSO1272/main_16.bin').read_bytes()
image=bytearray(IMG)+bytearray(0x1000000-len(IMG))
RET=0xBFE000; STACK=0xBFF000; CTX=0x8200; DEV=0x9000; CFG=0x9100; IFD=0x9200
def arm_ret(uc,addr,val):
    uc.mem_write(addr,b'\xe5\x9f\x00\x00\xe1\x2f\xff\x1e'+val.to_bytes(4,'big'))
def new():
    uc=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_BIG_ENDIAN); uc.mem_map(0,0x1000000); uc.mem_write(0,bytes(image))
    uc.mem_write(RET,(0xEAFFFFFE).to_bytes(4,'big')); return uc
def w(uc,a,*vals): uc.mem_write(a,b''.join(v.to_bytes(4,'big') for v in vals))
def call(uc,entry,*args,count=20000):
    for reg,v in zip((UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3),args): uc.reg_write(reg,v)
    uc.reg_write(UC_ARM_REG_LR,RET); uc.reg_write(UC_ARM_REG_SP,STACK)
    try: uc.emu_start(entry,RET,count=count)
    except UcError as e: print('ERR',e,hex(uc.reg_read(UC_ARM_REG_PC)))
    return uc.reg_read(UC_ARM_REG_R0)
for nif,cls,sub,prot,ret_e in [(1,0x08,0x06,0x50,1),(1,0xff,0xff,0x00,1),(2,0xff,0xff,0x00,1),
                               (1,0x06,0x01,0x01,1),(0,0xff,0xff,0x00,1),(1,0x08,0x06,0x50,0)]:
    uc=new(); arm_ret(uc,0xE0840,0); arm_ret(uc,0x254324,0); arm_ret(uc,0xE569C,ret_e)
    w(uc,0xB1EFC8,CTX); uc.mem_write(CTX+4,b'\x01'); w(uc,CTX+0xC,CFG); w(uc,CTX+0x10,IFD)
    uc.mem_write(CFG,bytes([9,2,0x20,0, nif,1,0,0x80,0x32]))
    uc.mem_write(IFD,bytes([9,4,0,0,2,cls,sub,prot,0]))
    seen=[]
    tr=[]
    uc.hook_add(UC_HOOK_CODE,lambda c,a,s_,u: tr.append(a))
    uc.hook_add(UC_HOOK_CODE,lambda c,a,s,u: seen.append(a) if a==0xE569C else None)
    r=call(uc,0x5116C,CTX)
    print('tr',[hex(x) for x in tr])
    print(f'nif={nif} class={cls:02x}/{sub:02x}/{prot:02x} e569c_ret={ret_e} -> r0={r:#x} aoap_called={bool(seen)} ctx38={int.from_bytes(uc.mem_read(CTX+0x38,4),"big"):#x}')
