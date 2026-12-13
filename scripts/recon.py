from pathlib import Path
import collections, hashlib, math, re, json, itertools
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'research'
def entropy(b):
    return round(-sum((n/len(b))*math.log2(n/len(b)) for n in collections.Counter(b).values()),6) if b else 0
magics={'ELF':b'\x7fELF','SquashFS_LE':b'hsqs','SquashFS_BE':b'sqsh','uImage':bytes.fromhex('27051956'),'gzip':b'\x1f\x8b\x08','xz':b'\xfd7zXZ\x00','zip':b'PK\x03\x04','UBI':b'UBI#','UBIFS':bytes.fromhex('31181006'),'GEMINI':b'GEMINI'}
rows=[]; blobs={}
for p in sorted((ROOT/'firmwares').rglob('*')):
    if not p.is_file() or p.suffix.lower() not in {'.up6', '.u88', '.fir'}: continue
    b=p.read_bytes(); rel=p.relative_to(ROOT).as_posix(); blobs[rel]=b
    hits={k:[m.start() for m in re.finditer(re.escape(v),b)] for k,v in magics.items()}
    strings=[(m.start(),m.group().decode('ascii')) for m in re.finditer(rb'[\x20-\x7e]{8,}',b)]
    (OUT/(p.stem+'_strings.txt')).write_text('\n'.join(f'{o:08x} {s}' for o,s in strings),encoding='utf-8')
    row={'path':rel,'size':len(b),'sha256':hashlib.sha256(b).hexdigest(),'first128_hex':b[:128].hex(),'last64_hex':b[-64:].hex(),'entropy':entropy(b),'entropy_64KiB':[entropy(b[i:i+65536]) for i in range(0,len(b),65536)],'magic_candidates':hits,'ascii_strings_min8':len(strings),'most_common_bytes':collections.Counter(b).most_common(5)}
    rows.append(row)
diffs=[]
for a,c in itertools.combinations(rows,2):
    if Path(a['path']).suffix.lower()!=Path(c['path']).suffix.lower(): continue
    x,y=blobs[a['path']],blobs[c['path']]; n=min(len(x),len(y)); changed=[i for i in range(n) if x[i]!=y[i]]
    blocks=[{'offset':i,'changed_bytes':sum(u!=v for u,v in zip(x[i:i+4096],y[i:i+4096]))} for i in range(0,n,4096) if x[i:i+4096]!=y[i:i+4096]]
    diffs.append({'a':a['path'],'b':c['path'],'same_size':len(x)==len(y),'changed_bytes_overlap':len(changed),'first_changed':changed[0] if changed else None,'last_changed':changed[-1] if changed else None,'changed_4KiB_blocks':blocks})
(OUT/'inventory.json').write_text(json.dumps(rows,indent=2)+'\n')
(OUT/'comparisons.json').write_text(json.dumps(diffs,indent=2)+'\n')
(OUT/'SHA256SUMS.txt').write_text(''.join(f"{r['sha256']}  {r['path']}\n" for r in rows))
for r in rows: print(r['path'],r['size'],r['entropy'],r['ascii_strings_min8'],{k:v[:12] for k,v in r['magic_candidates'].items() if v},r['first128_hex'])
for d in diffs: print(Path(d['a']).name,Path(d['b']).name,d['changed_bytes_overlap'],d['first_changed'],d['last_changed'],len(d['changed_4KiB_blocks']))
