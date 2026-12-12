"""Generate *real* tiny GLB geometry + incremental event fixtures, offline.
For M1 developer integration only: greybox, not photorealistic and not playable.
No Blender, server, third-party library, or model required. Output is derived data.
"""
import argparse, hashlib, json, struct
from pathlib import Path
from datetime import datetime, timezone


def box_glb(color):
    # Unit cube: face-local normals, outward-facing CCW triangles; Y-up.
    faces = [
        ((1,0,0), [(0.5,-0.5,-0.5),(0.5,0.5,-0.5),(0.5,0.5,0.5),(0.5,-0.5,0.5)]),
        ((-1,0,0), [(-0.5,-0.5,0.5),(-0.5,0.5,0.5),(-0.5,0.5,-0.5),(-0.5,-0.5,-0.5)]),
        ((0,1,0), [(-0.5,0.5,-0.5),(-0.5,0.5,0.5),(0.5,0.5,0.5),(0.5,0.5,-0.5)]),
        ((0,-1,0), [(-0.5,-0.5,0.5),(-0.5,-0.5,-0.5),(0.5,-0.5,-0.5),(0.5,-0.5,0.5)]),
        ((0,0,1), [(0.5,-0.5,0.5),(0.5,0.5,0.5),(-0.5,0.5,0.5),(-0.5,-0.5,0.5)]),
        ((0,0,-1), [(-0.5,-0.5,-0.5),(-0.5,0.5,-0.5),(0.5,0.5,-0.5),(0.5,-0.5,-0.5)]),
    ]
    positions=[]; normals=[]; indices=[]
    for i,(normal,vertices) in enumerate(faces):
        positions.extend(v for point in vertices for v in point)
        normals.extend(normal*4)
        b=i*4; indices.extend([b,b+1,b+2,b,b+2,b+3])
    p=struct.pack('<%sf'%len(positions),*positions); n=struct.pack('<%sf'%len(normals),*normals); ix=struct.pack('<%sH'%len(indices),*indices)
    binary=p+n+ix
    views=[{'buffer':0,'byteOffset':0,'byteLength':len(p),'target':34962}, {'buffer':0,'byteOffset':len(p),'byteLength':len(n),'target':34962}, {'buffer':0,'byteOffset':len(p)+len(n),'byteLength':len(ix),'target':34963}]
    document={'asset':{'version':'2.0','generator':'World Factory offline fixture'},'scene':0,'scenes':[{'nodes':[0]}],'nodes':[{'mesh':0}], 'meshes':[{'primitives':[{'attributes':{'POSITION':0,'NORMAL':1},'indices':2,'material':0}]}], 'materials':[{'pbrMetallicRoughness':{'baseColorFactor':color,'metallicFactor':0,'roughnessFactor':0.9}}], 'buffers':[{'byteLength':len(binary)}], 'bufferViews':views,'accessors':[{'bufferView':0,'componentType':5126,'count':24,'type':'VEC3','min':[-0.5]*3,'max':[0.5]*3},{'bufferView':1,'componentType':5126,'count':24,'type':'VEC3'},{'bufferView':2,'componentType':5123,'count':36,'type':'SCALAR'}]}
    j=json.dumps(document,separators=(',',':'),sort_keys=True).encode();j+=b' '*(-len(j)%4);binary+=b'\0'*(-len(binary)%4)
    return struct.pack('<4sII',b'glTF',2,12+8+len(j)+8+len(binary))+struct.pack('<I4s',len(j),b'JSON')+j+struct.pack('<I4s',len(binary),b'BIN\0')+binary


def make_fixture(root):
    root=Path(root);root.mkdir(parents=True,exist_ok=True)
    blobdir=root/'blobs';blobdir.mkdir(exist_ok=True)
    def save_json(name,v): (root/name).write_text(json.dumps(v,indent=2)+'\n')
    def asset(name,color):
        data=box_glb(color); h=hashlib.sha256(data).hexdigest();target=blobdir/(h+'.glb')
        if target.exists() and target.read_bytes()!=data: raise ValueError('corrupt existing blob')
        target.write_bytes(data)
        return {'op':'asset.bind','asset_ref':name+'@1.0.0','asset':{'sha256':h,'size_bytes':len(data),'media_type':'model/gltf-binary'}}
    def entity(eid,aref,pos,scale,overrides=None):
        return {'entity_id':eid,'parent_id':None,'asset_ref':aref+'@1.0.0','transform':{'position_m':pos,'rotation_deg':[0,0,0],'scale':scale},'overrides':overrides or {},'components':{},'initial_state':{},'chunk_id':'central'}
    def up(e):return {'op':'entity.upsert','entity':e}
    snap={'schema_version':1,'world_id':'offline-greybox','branch_id':'main','revision_id':'r0','stable_revision_id':None,'event_watermark':0,'entities':[],'assets':{},'environment':{},'playable':False,'provenance':{'mode':'synthetic_fixture'}}
    events=[]
    def commit(operations,reason):
        i=len(events)+1; events.append({'schema_version':1,'event_id':f'event-{i}','world_id':snap['world_id'],'branch_id':'main','sequence':i,'occurred_at':datetime.now(timezone.utc).isoformat(),'type':'revision.committed','run_id':'fixture','task_id':f'task-{i}','payload':{'base_revision':f'r{i-1}','revision_id':f'r{i}','stable_revision_id':None,'operations':operations,'reason':reason,'playable':False}})
    commit([asset('ground',[0.38,0.40,0.32,1]),asset('road',[0.18,0.18,0.17,1]),up(entity('ground','ground',[0,-0.25,0],[100,0.5,100])),up(entity('road','road',[0,0.01,0],[8,0.02,90]))],'Generated actual terrain and road greybox meshes')
    commit([asset('building',[0.68,0.68,0.65,1])]+[up(entity(f'building-{i+1}','building',[x,4,z],[10,8,12])) for i,(x,z) in enumerate([(-15,-20),(-15,0),(-15,20),(15,-10),(15,15)])],'Instantiated five buildings from one shared mesh')
    # A real new GLB material version, only one entity refers to it; no geometry changed.
    commit([asset('building-ochre',[0.76,0.50,0.24,1]),up(entity('building-3','building-ochre',[-15,4,20],[10,8,12]))],'Changed one building appearance; other four entities untouched')
    save_json('snapshot.json',snap);save_json('events.json',events)
    save_json('fixture-meta.json',{'kind':'procedural_greybox_fixture','playable':False,'photorealistic':False,'rights_note':'Generated primitive meshes, no external assets used. Not a published studio catalogue.','asset_count':4,'entity_count':7,'revision_count':3})
    return snap,events

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('output',type=Path);args=parser.parse_args();make_fixture(args.output)
    print(f'Wrote actual greybox GLBs and 3 scene commits to {args.output}. No live server or playable game generated.')
