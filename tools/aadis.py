import sys
from capstone import *
from pathlib import Path
IMG=Path(__file__).resolve().parents[1]/'research/decoded/LSO1272/main_16.bin'
data=IMG.read_bytes()
arm=Cs(CS_ARCH_ARM,CS_MODE_ARM|CS_MODE_BIG_ENDIAN)
thumb=Cs(CS_ARCH_ARM,CS_MODE_THUMB|CS_MODE_BIG_ENDIAN)
def dis(start,end,mode=None):
    if mode is None: mode='thumb' if (start&1) else 'arm'
    cs=thumb if mode=='thumb' else arm
    if mode=='thumb': start&=~1
    for ins in cs.disasm(data[start:end],start):
        print(f'{ins.address:08x}: {ins.bytes.hex():<10} {ins.mnemonic:<8} {ins.op_str}')
if __name__=='__main__':
    cmd=sys.argv[1]
    if cmd=='d':
        dis(int(sys.argv[2],0),int(sys.argv[3],0),sys.argv[4] if len(sys.argv)>4 else None)
    elif cmd=='lit':
        for a in sys.argv[2:]:
            v=int(a,0); b=v.to_bytes(4,'big'); i=0; hits=[]
            while True:
                i=data.find(b,i)
                if i<0: break
                hits.append(i); i+=1
            print(f'== {v:#x}: {len(hits)} hits: '+' '.join(hex(h) for h in hits))

def bl_target_thumb(h1,h2,addr):
    if (h1 & 0xF800)!=0xF000 or (h2 & 0x8000)==0:
        return None
    s=(h1>>10)&1; j1=(h2>>13)&1; j2=(h2>>11)&1
    i1=(j1^s^1)&1; i2=(j2^s^1)&1
    off=(s<<24)|(i1<<23)|(i2<<22)|((h1&0x3ff)<<12)|((h2&0x7ff)<<1)
    if off & (1<<24): off-=1<<25
    return (addr+4+off)&~1 if (h2 & 0x1000) else None
