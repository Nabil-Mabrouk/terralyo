"""Check structure, metadata, local links and JSON fixtures; optional jsonschema."""
from pathlib import Path
import json, re, sys
root=Path(__file__).resolve().parents[1]
errors=[]
index=json.loads((root/'skill-index.json').read_text())
seen=set()
for row in index:
    p=root/row['path']; name=row['name']
    if name in seen: errors.append('duplicate '+name)
    seen.add(name)
    if not p.is_file():errors.append('missing '+str(p));continue
    s=p.read_text(encoding='utf-8'); m=re.match(r'^---\nname: ([a-z0-9-]+)\ndescription: (.+)\n---\n',s)
    if not m or m[1]!=name or p.parent.name!=name or len(name)>64 or not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*',name):errors.append('frontmatter '+name)
    elif json.loads(m[2])!=row['description'] or len(row['description'])>1024:errors.append('description '+name)
    for link in re.findall(r'\]\(([^)]+)\)',s):
        if '://' not in link and not (p.parent/link).resolve().exists(): errors.append(f'{name}: broken link {link}')
    for heading in ['## Entrées requises','## Livrables attendus','## Procédure opérationnelle','## Critères d’acceptation et tests','## Échecs et stratégies de récupération','## Exemple de mission']:
        if heading not in s:errors.append(f'{name}: missing {heading}')
actual={p.parent.name for p in (root/'.agents/skills').glob('*/SKILL.md')}
if actual!=seen:errors.append('index mismatch')
for p in root.rglob('*.json'):
    try:json.loads(p.read_text(encoding='utf-8'))
    except Exception as e: errors.append(f'{p}: {e}')
try:
    import jsonschema
except ImportError:
    print('JSON Schema validation skipped (optional jsonschema not installed)')
else:
    for n in ('asset','entity','patch'):
        try: jsonschema.Draft202012Validator(json.loads((root/f'contracts/{n}.schema.json').read_text())).validate(json.loads((root/f'examples/{n}.example.json').read_text()))
        except Exception as e:errors.append(str(e))
    print('3 V1 schema fixtures checked')
    from referencing import Registry, Resource
    web=root/'contracts/web'
    schemas={p.name:json.loads(p.read_text()) for p in web.glob('*.schema.json')}
    registry=Registry().with_resources((v['$id'],Resource.from_contents(v)) for v in schemas.values())
    for name in ('snapshot','event','create-world','edit-request','skill-manifest','provenance'):
        try:
            sc=schemas[name+'.schema.json']; jsonschema.Draft202012Validator.check_schema(sc)
            jsonschema.Draft202012Validator(sc,registry=registry,format_checker=jsonschema.FormatChecker()).validate(json.loads((root/f'examples/web/{name}.example.json').read_text()))
        except Exception as e: errors.append(f'web {name}: {e}')
    try:
        v=jsonschema.Draft202012Validator(schemas['event.schema.json'],registry=registry,format_checker=jsonschema.FormatChecker())
        for e in json.loads((root/'examples/web/event-stream.example.json').read_text()): v.validate(e)
    except Exception as e: errors.append(f'web stream: {e}')
    print('6 V2 schema fixtures + event stream checked')
print(f'{len(seen)} skills checked; {len(errors)} errors')
for e in errors:print(e)
sys.exit(bool(errors))
