"""Build a cumulative 0.2.0 -> 0.2.5-test Lua change set for Campaign Duo Launcher."""
import base64, json, difflib, hashlib, shutil
from pathlib import Path
here=Path(__file__).resolve().parent
turned=here.parent/'turned'
baseline=turned/'src/moddata'
old=turned/'gearfix/installer/edits.json'
def sha(blob):return hashlib.sha256(blob).hexdigest()
assert sha(old.read_bytes())=='e3d77d62d9f419a3520218c4554626601ebd315ceb3eda39313e271659245f72'
delta=json.loads(old.read_bytes())
originalList='a8ab284396a270ab016fa9932b3aa96274a17558f28d7687f28ca7c09a3c037f'
delta.append(dict(Path='/Assets/tpp/script/list/TppMissionList.lua',Pack='',Old=originalList,New=originalList,Edits=[]))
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
    s=once(s,'"duo_mg1"','"duo_loot1"')
    reset='\n\tpcall(TppMission.DuoJeepReset)\n\tpcall(TppMission.DuoSceneReset)'
    for name in ('OnAllocate(n)','OnReload(n)','OnTerminate(e)'):
        k='function e.'+name
        s=once(s,k,k+reset)
    s=once(s,'\tmvars.duoGuns,','\tmvars.duoSceneCounts,mvars.duoSceneError=nil,nil\n\tmvars.duoGuns,')
    s=once(s,'local duoInfo =','local duoDemoCategory = Fox.StrCode32("Demo")\nlocal duoPlayerCategory = Fox.StrCode32("Player")\nlocal duoInfo =')
    k='function e.SetMessageFunction(e)'
    s=once(s,k,k+'\n\tif mvars then\n\t\tmvars.duoSceneBlocks=e.demo and e.demo.demoBlockList\n\t\tmvars.duoSceneBoss=e.sequence and e.sequence.DuoBeginBossDemo\n\tend')
    s=once(s,'\tlocal checkFulton =','\tif e==duoPlayerCategory then pcall(TppMission.DuoJeepMessage,i,a,p,t) end\n\tif e==duoDemoCategory then pcall(TppMission.DuoSceneEvent,i,a) end\n\tlocal checkFulton =')
    return s
def honeybee(s):
    # Share the local guarded entrance, including its 3-second timer and normal
    # sequence callbacks. Do not select a mission stage from a network string.
    prefix='\t\t\t\t\tmsg = "Enter", sender = "trap_start_boss",\n\t\t\t\t\tfunc = '
    start=s.index(prefix)+len(prefix)
    stop=s.index('\n\t\t\t\t},',start)
    original=s[start:stop]
    assert original.startswith('function()') and original.endswith('\n\t\t\t\t\tend')
    assert 'if this.CheckGetHoneyBee() then' in original
    guarded=original.replace('function()', 'rememberBossEntrance(function()\n\t\t\t\t\t\tif GkEventTimerManager.IsTimerActive("Timer_beforeDemo") then return end',1)
    s=s[:start]+guarded+')'+s[stop:]
    finish='msg = "Finish", sender = "Timer_beforeDemo",\n\t\t\t\t\tfunc = function()'
    s=once(s,finish,finish+'\n\t\t\t\t\t\tmvars.duoSceneMask=nil')
    anchor='sequences.Seq_Game_MainGame = {'
    return once(s,anchor,'''local enterBoss
local function rememberBossEntrance(fn)
    enterBoss=fn
    return fn
end
function this.DuoBeginBossDemo()
    if not enterBoss or TppSequence.GetCurrentSequenceName()~="Seq_Game_MainGame" then return end
    if GkEventTimerManager.IsTimerActive("Timer_beforeDemo") then return true end
    if this.CheckGetHoneyBee() then
        mvars.duoSceneMask=Dynamite.GetRealTime()+5
        enterBoss()
        return true
    end
end

'''+anchor)
def mission(s):
    s=once(s,norm(turned/'gearfix/gear.lua').decode().rstrip(),norm(here/'gear.lua').decode().rstrip())
    s=once(s,'\te.DynamiteLobbyUpdate()\n','\te.DynamiteLobbyUpdate()\n\te.DuoJeepTick()\n\te.DuoSceneTick()\n')
    for fn in ('EstablishedMissionClear','EstablishedMissionAbort','EstablishedGameOver'):
        start='function e.'+fn+'()'
        s=once(s,start,start+'\n\tpcall(e.DuoJeepReset)')
    for fn in ('SeizeReliefVehicleOnClear','SeizeReliefVehicleOnAbort','SeizeReliefVehicleOnForceGoToMb','ExecuteVehicleSaveCarryOnClear','ExecuteVehicleSaveCarryOnAbort'):
        start='function e.'+fn+'()'
        s=once(s,start,start+'\n\tlocal duoOk,duoBlock=pcall(e.DuoJeepBlocksSave,'+str('Carry' in fn).lower()+')\n\tif duoOk and duoBlock then return end')
    for module in ('scene.lua','jeep.lua'):
        s=once(s,'function e.DynamiteExfilUpdate()',norm(here/module).decode().rstrip()+'\nfunction e.DynamiteExfilUpdate()')
    return s
def missions(s):
    head='function a.GetMissionPackagePath(p)'
    s=once(s,head,'''local function duoJeepPacks(code,packs)
    if type(packs)~="table" or not TppMain.IsCoop(code) or not Dynamite.IsLobbyClient() then return end
    local pick=TppMission.duoDeployment
    if type(pick)~="string" or TppMission.DynamiteParseSelect(pick)~=code then return end
    local actual={}
    for _,path in ipairs(packs) do actual[path]=true end
    local assets=TppDefine.MISSION_COMMON_PACK
    for _,path in ipairs({assets.EAST_LV,assets.WEST_LV}) do
        if type(path)=="string" and not actual[path] then table.insert(packs,path) actual[path]=true end
    end
end
'''+head)
    return once(s,'\treturn a\nend\nif Mission.SetLocationPackagePathFunc','\tpcall(duoJeepPacks,p,a)\n\treturn a\nend\nif Mission.SetLocationPackagePathFunc')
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
    func={'TppMain.lua':main,'TppMission.lua':mission,'s10040_sequence.lua':honeybee,'TppMissionList.lua':missions}.get(rel.name)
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
assert changed==4 and len(delta)==44
result=here/'edits.json'
result.write_bytes(json.dumps(delta,indent=2).encode('ascii'))
print('0.2.5-test',result.stat().st_size,sha(result.read_bytes()))
