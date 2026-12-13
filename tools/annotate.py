import sys,re
from aadis import dis,data
start=int(sys.argv[1],0); end=int(sys.argv[2],0)
mode=sys.argv[3] if len(sys.argv)>3 else None
from capstone import Cs,CS_ARCH_ARM,CS_MODE_ARM,CS_MODE_THUMB,CS_MODE_BIG_ENDIAN
cs=Cs(CS_ARCH_ARM,(CS_MODE_THUMB if (mode=='thumb' or (mode is None and start&1)) else CS_MODE_ARM)|CS_MODE_BIG_ENDIAN)
a=start&~1
for ins in cs.disasm(data[a:end],a):
    note=''
    m=re.search(r'\[pc, #(-?0x[0-9a-f]+)\]',ins.op_str)
    if m:
        imm=int(m.group(1),16)
        t=((ins.address+4)&~3)+imm if cs.mode & CS_MODE_THUMB else (ins.address+8)+imm
        if 0<=t<=len(data)-4:
            v=int.from_bytes(data[t:t+4],'big')
            note=f'  ; [{t:#x}]={v:#x}'
    print(f'{ins.address:08x}: {ins.bytes.hex():<10} {ins.mnemonic:<8} {ins.op_str}{note}')
