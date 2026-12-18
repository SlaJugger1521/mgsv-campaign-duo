from pathlib import Path
import json, base64, hashlib, difflib
root=Path(__file__).resolve().parent
src=root.parent/'src'/'moddata'
tmp=root/'temp'/'moddata'
out=root/'installer'
def sha(b):return hashlib.sha256(b).hexdigest()
def norm(p):return p.read_bytes().replace(b'\r\n',b'\n')
def sub(s,old,new):
    assert s.count(old)==1, (old,s.count(old))
    return s.replace(old,new)
def mission(s):
    s=sub(s,'function e.DynamiteExfilUpdate()',norm(root/'gear.lua').decode().rstrip()+'\nfunction e.DynamiteExfilUpdate()')
    s=sub(s,'\te.DuoTick(now)\n','\te.DuoTick(now)\n\te.DuoGunTick(now)\n')
    s=sub(s,'\tPlayRecord.RegistPlayRecord("MISSION_CLEAR")\n','''\tPlayRecord.RegistPlayRecord("MISSION_CLEAR")
	if TppMain.IsCoop(vars.missionCode) then
		mvars.duoClosing = true
		e.dyn_hostReadyAt = nil
		e.dyn_hostWaitLanding = false
		if Dynamite.IsHost() then
			pcall(Dynamite.SetLobbyReady,0)
		end
		Dynamite.Log("duo: mission finished, closing session")
	end
''')
    s=sub(s,'\tif e.dyn_hostReadyAt and now >= e.dyn_hostReadyAt then','''\tif TppMain.IsCoop(vars.missionCode) and (mvars.duoClosing or
		svars.mis_isDefiniteMissionClear or mvars.mis_isReserveMissionClear) then return end
	if e.dyn_hostReadyAt and now >= e.dyn_hostReadyAt then''')
    return s
def main(s):
    s=sub(s,'\tmvars.duoReported = nil','''\tmvars.duoReported = nil
	mvars.duoClosing, mvars.duoEndNotice = nil, nil
	mvars.duoGuns, mvars.duoGunWarning, mvars.duoGunNext = nil, nil, nil
	pcall(Dynamite.SetLobbyMemberData, "duo_mg1", "")''')
    s=sub(s,'\tif checkFulton then pcall(duoFultonSeen, a, p, pending) end','''\tif checkFulton then
		pcall(duoFultonSeen, a, p, pending)
		pcall(TppMission.DuoGunEvent, a, pending)
	end''')
    return s
def notices(s):
    for who in ('Client','Host'):
        arg='("'+who+' Player Disconnected!")'
        s=sub(s,'TppUiCommand.AnnounceLogView'+arg,'TppMission.DuoSessionNotice'+arg)
    return s
edits=[]
live={a["Path"]:a["New"] for a in json.loads((root.parent/'mainpatch/edits.json').read_text())}
def add(p,fn):
    b=norm(p)
    new=fn(b.decode('utf-8')).encode('utf-8')
    rel=p.relative_to(src)
    pack=''
    if rel.parts[0]=='standalone':
        name='/Assets/tpp/script/lib/'+p.name
    else:
        name='/'+Path(*rel.parts[1:]).as_posix()
        code=p.stem.split('_')[0]
        pack=f'/Assets/tpp/pack/mission2/story/{code}/{code}_area.fpkd'
    if name in live: assert sha(b)==live[name],name
    dst=tmp/rel
    dst.parent.mkdir(exist_ok=True,parents=True)
    dst.write_bytes(new)
    a=b.splitlines(keepends=True)
    changes=[]
    z=new.splitlines(keepends=True)
    for kind,i,j,k,l in difflib.SequenceMatcher(None,a,z,autojunk=False).get_opcodes():
        if kind!='equal':
            changes.append(dict(Offset=len(b''.join(a[:i])),Delete=len(b''.join(a[i:j])),Add=base64.b64encode(b''.join(z[k:l])).decode()))
    copies={"s10070":4,"s10150":3,"s10151":2}.get(p.stem.split('_')[0],1)
    for i in range(1,copies+1):
        target=pack if copies==1 else pack.replace('_area.fpkd',f'_area{i:02}.fpkd')
        edits.append(dict(Path=name,Pack=target,Old=sha(b),New=sha(new),Edits=changes))
add(src/'standalone/TppMission.lua',mission)
add(src/'standalone/TppMain.lua',main)
for p in sorted(src.glob('s*_area_fpkd/**/s*_sequence.lua')):
    if b'Host Player Disconnected!' in norm(p):add(p,notices)
assert len(edits)==43 and len({x['Pack'] or x['Path'] for x in edits})==43
(out/'edits.json').write_text(json.dumps(edits,indent=2),encoding='ascii')
print(len(edits),'scripts,',sum(len(a['Edits']) for a in edits),'edits')
