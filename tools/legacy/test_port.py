from pathlib import Path
from unicorn import *
from unicorn.arm_const import *
import sys
sys.path.insert(0,'/home/opencode/Projects/ax1000-escape/scripts')
import trace_usb_lifecycle as L
IMG=Path('/home/opencode/Projects/ax1000-escape/research/decoded/LSO1272/main_16.bin').read_bytes()
PORT=0xD50000; DEV=0xD51000; CFG=0xD52000; XFER=0xD53000
uc=L.new_core(L.load_image(Path('/home/opencode/Projects/ax1000-escape/research/decoded/LSO1272/main_16.bin')))
# host init registry + bind env
L.wipe(uc); L.register_stock_drivers(uc); L.prepare_bind(uc)
# extra stubs
for a in (0x7886,0x7892,0x7916E,0x77AB6):
    uc.mem_write(a,b'\x20\x00\x47\x70')
L.thumb_zero(uc,0x7AC10)  # will be replaced by hook behavior
# port state
uc.mem_write(PORT,bytes(0x600))
L.write_words(uc,PORT+8,DEV); L.write_words(uc,PORT+0xC,CFG); L.write_words(uc,PORT+4,0)
uc.mem_write(PORT+5,b'\x01')
# descriptors
dev=bytes.fromhex('1201000200000040d118e74e010203010001')
cfg=bytes.fromhex('090220000101008032')+bytes.fromhex('090400000206010100')+bytes.fromhex('0705810240000007050202400000')
uc.mem_write(DEV,dev); uc.mem_write(CFG,cfg)
# transfer completion hook
desc={'dev':dev,'cfg':cfg}
def xfer(core,addr,size,user):
    r0=core.reg_read(UC_ARM_REG_R0)
    wv=core.mem_read(r0+0x36,2); wval=(wv[1]<<8)|wv[0]
    wl=core.mem_read(r0+0x3A,2); wlen=(wl[1]<<8)|wl[0]
    buf=core.reg_read(UC_ARM_REG_R1)
    # buffer is at [r0+0x10] per 0x77f52; r1 is the builder arg, not the transfer struct
    ptr=int.from_bytes(core.mem_read(r0+0x10,4),'big')
    data = dev if wval==0x0100 else (cfg if wval==0x0200 else b'')
    n=min(len(data),wlen)
    core.mem_write(ptr,data[:n])
    core.mem_write(r0+0x1C,(n).to_bytes(4,'big'))
    core.mem_write(r0+0x24,(0).to_bytes(4,'big'))
    core.reg_write(UC_ARM_REG_R0,0)
    core.reg_write(UC_ARM_REG_PC,core.reg_read(UC_ARM_REG_LR))
uc.hook_add(UC_HOOK_CODE,xfer,begin=0x7AC10,end=0x7AC10)
hooks=[]
uc.hook_add(UC_HOOK_CODE,lambda c,a,s_,u:hooks.append((hex(a),c.reg_read(UC_ARM_REG_R0))) if a in (0x78A60,0x78A64,0x78A86,0x78A88,0x77AF4,0x779BC,0x7836A,0x78816,0x7881A,0x78828,0x7882C,0x78074,0x780C0) else None)
binds=[]; attaches=[]
L.record(uc,0x513B0,1,binds)
L.record(uc,0x5116C,1,attaches)
print('789D8 ret',hex(L.call(uc,0x789D8|1,PORT)))
print('port+10',hex(L.read_word(uc,PORT+0x10)),'expected',hex(CFG+9))
print('bind result',binds,'attach calls',attaches)
print('aa entry',L.aa_entry(uc))
print('hooks',hooks[:30])
