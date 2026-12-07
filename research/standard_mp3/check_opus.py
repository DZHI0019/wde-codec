"""Inspect normal Ogg Opus packet TOCs with FFprobe."""
import argparse,json,subprocess,re
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument("directory",type=Path);a=p.parse_args()
rows=[]
for f in sorted(a.directory.glob("*-opus-*.opus")):
 d=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_packets","-show_data","-select_streams","a","-show_entries","packet=data","-of","json",str(f)]))
 configs=[]
 for packet in d["packets"]:
  m=re.search(r"00000000:\s*([0-9a-fA-F]{2})",packet["data"])
  configs.append(int(m[1],16)>>3)
 rows.append(dict(file=f.name,packets=len(configs),celt_only=sum(c>=16 for c in configs),configs=sorted(set(configs))))
print(json.dumps(rows,indent=2))
