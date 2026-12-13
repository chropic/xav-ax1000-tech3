"""Compare extracted applications and record targeted, offset-bearing evidence."""
from pathlib import Path
import re,json,hashlib
root=Path(__file__).resolve().parents[1]; base=root/'research/decoded'
terms=[b'KRSELECO',b'TAMUL1234',b'TMM9200',b'[FIRM] SHA256 Decrypto fail',b'[FIRM] RSA Decrypto fail',b'[FIRM] Compare (Verifying tampering) fail !!!',b'Hash_Value',b'RTOS',b'OpenSSL',b'MatrixSSL']
rows=[]
for ver in ['1250','1272','2000']:
 for name in ['main_16.bin','recovery_16.bin']:
  b=(base/f'LSO{ver}'/name).read_bytes()
  rows.append({'version':ver,'file':name,'size':len(b),'sha256':hashlib.sha256(b).hexdigest(),'first64_hex':b[:64].hex(),'term_offsets':{t.decode():[m.start() for m in re.finditer(re.escape(t),b)] for t in terms}})
def strings(b): return {m.group().decode():m.start() for m in re.finditer(rb'[\x20-\x7e]{8,}',b)}
x=strings((base/'LSO1272/main_16.bin').read_bytes());y=strings((base/'LSO2000/main_16.bin').read_bytes())
delta={kind:sorted([{'offset':mapping[s],'text':s} for s in keys],key=lambda t:t['offset']) for kind,mapping,keys in [('added_strings',y,y.keys()-x.keys()),('removed_strings',x,x.keys()-y.keys())]}
(root/'research/main_string_delta.json').write_text(json.dumps(delta,indent=2)+'\n')
(root/'research/decoded_evidence.json').write_text(json.dumps(rows,indent=2)+'\n')
print('Saved decoded evidence and string differences. String boundaries can include adjacent code bytes; apparent additions require checking exact substrings.')
