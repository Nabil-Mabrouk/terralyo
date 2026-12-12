"""Read-only local inventory; no installs, network calls or secrets."""
import json, os, platform, shutil, sys
from pathlib import Path
r=Path(__file__).resolve().parents[1]
usage=shutil.disk_usage(r)
result={'platform':platform.platform(),'python':sys.version.split()[0],'logical_cpus':os.cpu_count(),'disk_free_bytes':usage.free,'tools':{x:shutil.which(x) for x in ('git','node','npm','docker','blender','godot','codex','claude','ollama','psql','nvidia-smi')},'notes':'Paths only; versions, GPU/RAM and VPS capabilities require separate actual measurements. No secrets read.'}
print(json.dumps(result,indent=2))
