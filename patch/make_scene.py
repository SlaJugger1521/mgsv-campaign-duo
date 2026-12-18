"""Build a cumulative 0.2.0 -> 0.2.2-test Lua change set for Campaign Duo Launcher."""
import base64, json, difflib, hashlib, shutil
from pathlib import Path
here=Path(__file__).resolve().parent
turned=here.parent/'turned'
baseline=turned/'src/moddata'
old=turned/'gearfix/installer/edits.json'
def sha(blob):return hashlib.sha256(blob).hexdigest()
assert sha(old.read_bytes())=='e3d77d62d9f419a3520218c4554626601ebd315ceb3eda39313e271659245f72'
delta=json.loads(old.read_bytes())
def norm(p):return p.read_bytes().replace(b'\r\n',b'\n')
def edit(input,rec):
    assert sha(input)==rec['Old'],rec['Path']
    chunks=[]
    off=0
    for ch in rec['Edits']:
        chunks.extend((input[off:ch['Offset']],base64.b64decode(ch['Add'])))
        off=ch['Offset']+ch['Delete']
    result=b''.join(chunks)+input[off:]
    assert sha(result)==rec['New'],rec['Path']
    return result
def once(text,subject,replacement):
    assert text.count(subject)==1,subject
    return text.replace(subject,replacement)
def main(s):
    reset='\n\tpcall(TppMission.DuoSceneReset)'
    for name in ('OnAllocate(n)','OnReload(n)','OnTerminate(e)'):
        k='function e.'+name
        s=once(s,k,k+reset)
    s=once(s,'\tmvars.duoGuns,','\tmvars.duoSceneCounts,mvars.duoSceneError=nil,nil\n\tmvars.duoGuns,')
    s=once(s,'local duoInfo =','local duoDemoCategory = Fox.StrCode32("Demo")\nlocal duoInfo =')
    s=once(s,'\tlocal checkFulton =','\tif e==duoDemoCategory then pcall(TppMission.DuoSceneEvent,i,a) end\n\tlocal checkFulton =')
    return s
def mission(s):
    s=once(s,'\te.DynamiteLobbyUpdate()\n','\te.DynamiteLobbyUpdate()\n\te.DuoSceneTick()\n')
    s=once(s,'function e.DynamiteExfilUpdate()',norm(here/'scene.lua').decode().rstrip()+'\nfunction e.DynamiteExfilUpdate()')
    return s
dest=here/'sim/moddata'
for p in baseline.rglob('*.lua'):
    dst=dest/p.relative_to(baseline)
    dst.parent.mkdir(exist_ok=True,parents=True)
    shutil.copyfile(p,dst)
changed=0
for rec in delta:
    name=rec['Path']
    if not rec['Pack']:rel=Path('standalone')/Path(name).name
    else:rel=Path(Path(name).parent.name+'_area_fpkd')/name.lstrip('/')
    data=norm(baseline/rel)
    latest=edit(data,rec)
    func={'TppMain.lua':main,'TppMission.lua':mission}.get(rel.name)
    if func:
        new=func(latest.decode()).encode()
        before=data.splitlines(True);after=new.splitlines(True)
        ops=[]
        for kind,i,j,k,l in difflib.SequenceMatcher(None,before,after,autojunk=False).get_opcodes():
            if kind=='equal':continue
            ops.append(dict(Offset=len(b''.join(before[:i])),Delete=len(b''.join(before[i:j])),Add=base64.b64encode(b''.join(after[k:l])).decode()))
        rec.update(Edits=ops,New=sha(new))
        latest=edit(data,rec)
        changed+=1
    (dest/rel).write_bytes(latest)
assert changed==2 and len(delta)==43
result=here/'edits.json'
result.write_bytes(json.dumps(delta,indent=2).encode('ascii'))
print('0.2.2-test',result.stat().st_size,sha(result.read_bytes()))
