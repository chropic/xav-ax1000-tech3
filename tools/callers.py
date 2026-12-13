import sys
from aadis import data
TARGETS=[int(x,0)&~1 for x in sys.argv[1:]]
for t in TARGETS:
    hits=[]
    for a in range(0,len(data)-4,2):
        h1=int.from_bytes(data[a:a+2],'big'); h2=int.from_bytes(data[a+2:a+4],'big')
        if (h1&0xF800)!=0xF000 or (h2&0xC000)!=0xC000: continue
        s=(h1>>10)&1; j1=(h2>>13)&1; j2=(h2>>11)&1
        i1=(j1^s^1)&1; i2=(j2^s^1)&1
        off=(s<<24)|(i1<<23)|(i2<<22)|((h1&0x3ff)<<12)|((h2&0x7ff)<<1)
        if off&(1<<24): off-=1<<25
        dst=a+4+off
        dst = dst if (h2&0x1000) else (dst&~3)
        if (dst&~1)==t: hits.append((a,'blx' if not (h2&0x1000) else 'bl'))
    # arm B/BL
    for a in range(0,len(data)-4,4):
        w=int.from_bytes(data[a:a+4],'big')
        if (w>>25)&7 in (5,):
            off=w&0xffffff
            if off&0x800000: off-=0x1000000
            dst=a+8+(off<<2)
            if dst&~1==t: hits.append((a,'arm'))
    print(hex(t),len(hits),' '.join(f'{h:#x}{k}' for h,k in hits[:60]))
