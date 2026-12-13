"""Validate and extract known single-member RARs from decoded FIR copies."""
from pathlib import Path
import subprocess, hashlib, json, zlib, re, shutil
root=Path(__file__).resolve().parents[1]; base=root/'research/decoded'; report=[]
for p in sorted(base.glob('LSO*.bin')):
 b=p.read_bytes(); stored=int.from_bytes(b[-16:-12],'big'); calculated=sum(b[:-16])%(2**31)
 assert stored==calculated,(p,'checksum')
 row={'image':p.name,'sha256':hashlib.sha256(b).hexdigest(),'checksum_stored':stored,'checksum_calculated':calculated,'archives':[]}
 for off,name in [(0x2800,'recovery_16.bin'),(0x80000,'main_16.bin')]:
  size=int.from_bytes(b[off-4:off],'big'); assert 0<size<=len(b)-off
  archive=base/f'{p.stem}_{hex(off)}.rar'; archive.write_bytes(b[off:off+size])
  entries=subprocess.check_output(['tar','-tf',str(archive)],text=True).splitlines(); assert entries==[name],entries
  dest=base/p.stem;dest.mkdir(exist_ok=True)
  seven_zip = shutil.which('7z') or shutil.which('7za') or shutil.which('7zz')
  assert seven_zip, '7z is required to extract the RAR members'
  subprocess.run([seven_zip, 'e', '-y', str(archive), '-o' + str(dest), name], check=True, stdout=subprocess.DEVNULL)
  data=(dest/name).read_bytes(); rar=archive.read_bytes()
  # RAR4 file header follows 7-byte marker and 13-byte main header.
  assert rar[22]==0x74
  expected_size=int.from_bytes(rar[31:35],'little'); expected_crc=int.from_bytes(rar[36:40],'little')
  assert len(data)==expected_size,(len(data),expected_size)
  assert zlib.crc32(data)==expected_crc,'RAR file CRC'
  strings=[{'offset':m.start(),'text':m.group().decode()} for m in re.finditer(rb'[\x20-\x7e]{8,}',data)]
  (dest/(name+'.strings.txt')).write_text('\n'.join(f"{s['offset']:08x} {s['text']}" for s in strings),encoding='utf-8')
  row['archives'].append({'offset':off,'archive_size':size,'archive_sha256':hashlib.sha256(rar).hexdigest(),'member':name,'unpacked_size':len(data),'crc32':f'{expected_crc:08x}','sha256':hashlib.sha256(data).hexdigest(),'ascii_string_count':len(strings)})
 report.append(row)
(root/'research/decoded_inventory.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report,indent=2))
