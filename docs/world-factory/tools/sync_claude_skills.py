"""Copy canonical skills into Claude's project discovery path, without symlink requirements.
Only files listed in a prior generated manifest may be overwritten if unchanged.
Refuse modifications to user-owned files. Run after canonical updates.
"""
from pathlib import Path
import hashlib, json, shutil, sys
root=Path(__file__).resolve().parents[1]
src=root/'.agents/skills'; dst=root/'.claude/skills'; manifest=root/'.claude/skills-generated.json'
old=json.loads(manifest.read_text()) if manifest.exists() else {}
new={}; copies=[]
def sha(b):return hashlib.sha256(b).hexdigest()
for p in sorted(src.rglob('*')):
    if p.is_file():
        rel=p.relative_to(src); t=dst/rel; data=p.read_bytes(); k=rel.as_posix()
        if t.exists() and sha(t.read_bytes()) not in (old.get(k),sha(data)):
            sys.exit(f'Refusing to overwrite modified/manual Claude skill: {t}')
        if t.is_symlink() or any(q.is_symlink() for q in t.parents if q==dst or dst in q.parents):
            sys.exit(f'Refusing symlink target: {t}')
        copies.append((t,data));new[k]=sha(data)
for t,data in copies:
    t.parent.mkdir(parents=True,exist_ok=True); t.write_bytes(data)
manifest.parent.mkdir(parents=True,exist_ok=True);manifest.write_text(json.dumps(new,indent=2)+'\n')
print(f'Synchronized {len(new)} files; source .agents/skills remains canonical.')
