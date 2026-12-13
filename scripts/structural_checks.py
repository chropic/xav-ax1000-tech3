from pathlib import Path
import json, collections, re, zlib, hashlib, urllib.request
root=Path(__file__).resolve().parents[1]
results=[]
for p in sorted((root/'firmwares').rglob('*')):
 if not p.is_file() or p.suffix.lower() not in {'.up6', '.u88', '.fir'}: continue
 b=p.read_bytes(); blocks=collections.Counter(b[i:i+16] for i in range(128,len(b)-15,16))
 candidates=[]
 for m in re.finditer(b'\x1f\x8b\x08',b):
  try:
   d=zlib.decompressobj(31); out=d.decompress(b[m.start():],16*1024*1024)
   candidates.append({'offset':m.start(),'valid_complete_stream':d.eof,'output_size':len(out)})
  except zlib.error as e: candidates.append({'offset':m.start(),'valid_complete_stream':False,'error':str(e)})
 results.append({'path':p.relative_to(root).as_posix(),'aligned_blocks_from_offset_128': [{'hex':k.hex(),'count':v} for k,v in blocks.most_common(3)],'gzip_validation':candidates})
a=(root/'firmwares/XAV-AX1000_v127/LMC1272.U88').read_bytes(); b=(root/'firmwares/XAV-AX1000_v200/LMC2000.U88').read_bytes()
diff=[{'offset':i,'offset_hex':hex(i),'v127':x,'v200':y,'xor':x^y} for i,(x,y) in enumerate(zip(a,b)) if x!=y]
(root/'research/structural_checks.json').write_text(json.dumps({'files':results,'LMC_127_to_200_exact_diff':diff},indent=2)+'\n')
# Verify preserved input files against the first-pass manifest.
for line in (root/'firmwares/SHA256SUMS.txt').read_text().splitlines():
 digest,name=line.split('  ',1)
 assert hashlib.sha256((root/name).read_bytes()).hexdigest()==digest,name
print('All nine input hashes verified; structural checks saved.')
