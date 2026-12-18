"""Two independent Lua 5.1 VMs. Steam and rendering are simulated, terminal and lookup use reference Lua."""
from pathlib import Path
import sys, random, unittest, re
here=Path(__file__).resolve().parent
src=here.parent/'turned'
sys.path.insert(0,str(src))
import native_fulton_probe as probe
from lupa.lua51 import LuaRuntime
gear=(here/'gear.lua').read_text('utf-8')
ref=(src/'gear-reference.lua').read_text('utf-8-sig')
def section(name):
    p=ref.index('function this.'+name+'(')
    return ref[p:ref.index('\nend',p)+4]
lookup='local this=TppGimmick; local StrCode32=Fox.StrCode32; local GetTypeIndex=GameObject.GetTypeIndex\n'+'\n'.join(section(n) for n in ('SetUpIdentifierTable','GetGimmickID','GetGameObjectId','SetVisibility','Hide'))
tag='4499988862,10036,3504079544,0,0'
boot="""
local old=GameObject.GetTypeIndex
local kind=TppGameObject.GAME_OBJECT_TYPE_MACHINEGUN
local box=TppGameObject.GAME_OBJECT_TYPE_FULTONABLE_CONTAINER
local aa=TppGameObject.GAME_OBJECT_TYPE_GATLINGGUN
local mortar=TppGameObject.GAME_OBJECT_TYPE_MORTAR
local extra={[5]=box,[6]=box,[7]=mortar,[8]=aa,[9]=aa,[10]=box,[11]=box,[12]=box}
first=100+playerIndex*200
GameObject.GetTypeIndex=function(id)
 if extra[id-first] then return extra[id-first] end
 if id>=first and id<first+5 then return kind end
 if id==65535 then return 0 end
 return old(id)
end
Fox.StrCode32=function(s) return ({a=98,b=99})[s] or tonumber(s) or s end
Fox.PathFileNameCode32=function(s) return ({afgh=911,mafr=912})[s] end
TppDefine.FULTONABLE_GIMMICK_TYPE={[kind]=1,[aa]=1,[mortar]=1}
ready=true
Gimmick.GetGameObjectId=function(t,n,d)
 if wrongId then return true,first end
 if tonumber(n) then return ready,ready and first+tonumber(n)-98 or 65535 end
 return ready,ready and (first+(n=="b" and 1 or 0)+(d=="mafr" and 2 or 0)) or 65535
end
hidden={}
Gimmick.InvisibleGimmick=function(t,n,d,x)
 assert((t==kind or t==aa or t==mortar or t==box) and x==true and ready)
 if hideFail then error("simulated hide failure") end
 table.insert(hidden,n..d)
end
containerLogs={}
Gimmick.CallFindContainerResourceLog=function(k,r) table.insert(containerLogs,{k,r}) end
TppMotherBaseManagement.AddTempGimmickResource=function(arg)
 assert(type(arg.reduceAmount)=="boolean")
 table.insert(containers,arg)
 if terminalFail then error("simulated container failure after submit") end
end
awards={}
TppMotherBaseManagement.AddTempResource=function(arg)
 assert(arg.count==1); table.insert(awards,arg.resourceId)
 if terminalFail then error("injected post-credit failure") end
end
memberCount=2
incoming=""
outgoing=""
logs={}
notices={}
TppUiCommand={AnnounceLogView=function(x) table.insert(notices,x) end}
Dynamite={
 IsHost=function() return playerIndex==0 end,
 Log=function(s) table.insert(logs,s) end,
 HasLobbyPartner=function() return true end,
 GetMemberCount=function() return memberCount end,
 SetLobbyMemberData=function(k,v) assert(k=="duo_loot1");outgoing=v;return true end,
 GetPartnerMemberData=function(k) assert(k=="duo_loot1"); return incoming end,
}
TppMain={IsCoop=function(n) return n==10036 end}
TppMission.CheckMissionState=function() return not cutscene end
TppMission.IsFOBMission=function() return fob end
TppMission.DynamiteParseSelect=function(x) return tonumber(x:match("^%d+,(%d+),")) end
"""
setup="""
Tpp.MergeTable=function(t,src) for k,v in pairs(src) do t[k]=v end end
local gun=TppGameObject.GAME_OBJECT_TYPE_MACHINEGUN
TppGimmick.SetUpIdentifierTable({
 field_gun001={type=gun, locatorName='a',dataSetName='afgh'},
 field_gun002={type=gun, locatorName='b',dataSetName='afgh'},
 other_gun001={type=gun, locatorName='a',dataSetName='mafr'},
 bridge_cntn001={type=TppGameObject.GAME_OBJECT_TYPE_FULTONABLE_CONTAINER,locatorName='103',dataSetName='afgh'},
 bridge_cntn002={type=TppGameObject.GAME_OBJECT_TYPE_FULTONABLE_CONTAINER,locatorName='104',dataSetName='afgh'},
 bridge_mortar001={type=TppGameObject.GAME_OBJECT_TYPE_MORTAR,locatorName='105',dataSetName='afgh'},
 bridge_aa001={type=TppGameObject.GAME_OBJECT_TYPE_GATLINGGUN,locatorName='106',dataSetName='afgh'},
 bridge_aa002={type=TppGameObject.GAME_OBJECT_TYPE_GATLINGGUN,locatorName='107',dataSetName='afgh'},
 lab_cntn001={type=TppGameObject.GAME_OBJECT_TYPE_FULTONABLE_CONTAINER,locatorName='108',dataSetName='afgh'},
 lab_cntn002={type=TppGameObject.GAME_OBJECT_TYPE_FULTONABLE_CONTAINER,locatorName='109',dataSetName='afgh'},
 mission_prop={type=TppGameObject.GAME_OBJECT_TYPE_FULTONABLE_CONTAINER,locatorName='110',dataSetName='afgh'},
 other_container={type=13, locatorName='a',dataSetName='afgh'}
})
local e=TppMission
"""
class Client:
    def __init__(self,index,active=True,retail=False):
        self.vm=v=LuaRuntime()
        self.g=g=v.globals()
        g.playerIndex=index
        v.execute(probe.STUBS)
        v.execute(boot)
        g.Tpp=v.execute(probe.TPP)
        g.TppTerminal=v.execute(probe.TERMINAL)
        if retail:
            # Run the normal delivery handlers from the local game against
            # stubbed engine endpoints, not replacement reward logic.
            file=src/'basebuild/cr-assembly/00_dat/1d12c43e0cc0b.lua'
            text=file.read_text('utf-8-sig')
            start=text.index('function e.OnFultonContainer(')
            end=text.index('function e.OnFultonBuddy(',start)
            v.execute('local e,t=TppTerminal,TppMotherBaseManagementConst\n'+text[start:end])
        g.TppTerminal.OnAllocate(v.table())
        g.TppTerminal.MakeMessage()
        g.TppMission.duoDeployment=tag
        v.execute(lookup)
        v.execute(setup+gear)
        self.time=0
        if active:self.tick()
    def tick(self,n=1):
        for i in range(n):
            self.time+=0.5
            self.g.TppMission.DuoGunTick(self.time)
        assert not self.g.mvars.duoGunWarning, list(self.g.logs.values())
    def native(self,num=0,resource=1845465265,sender=None,loc=None,path=911,both=True,reduced=0):
        g=self.g
        obj=g.first+num
        probe.event(g,'Fulton',obj,loc if loc else 98+num,path,resource)
        if both:self.finish(num,sender,reduced)
    def finish(self,num,sender=None,reduced=0):
        g=self.g
        obj=g.first+num
        pending=g.mvars.trm_fultonInfo[obj]
        probe.event(g,'FultonInfo',obj,sender if sender!=None else g.playerIndex,reduced)
        g.TppMission.DuoGunEvent(obj,pending)
    def read(self,sender):
        sender.tick()
        self.g.incoming=sender.g.outgoing
        self.tick()
    def result(self):return len(self.g.awards),len(self.g.hidden)

class TestLoot(unittest.TestCase):
    def test_guest_to_host_including_retail(self):
        for retail in [False,True]:
            for idx in (0,1):
                a,b=Client(idx,retail=retail),Client(1-idx,retail=retail)
                a.g.fultonGrade=4
                b.g.fultonGrade=1
                a.native(5,999)
                a.native(6,999,reduced=1)
                b.read(a)
                b.tick(20)
                a.read(b)
                for p in (a,b):
                    self.assertEqual(len(p.g.containers),2,list(p.g.logs.values()))
                    costs={r.gimmickName:r.reduceAmount for r in p.g.containers.values()}
                    self.assertEqual(costs,{'bridge_cntn001':False,'bridge_cntn002':True})
                    self.assertEqual(len(p.g.containerLogs),2)
                    self.assertEqual(len(p.g.awards),0)
                self.assertEqual((len(b.g.hidden),len(a.g.hidden)),(2,0))
                self.assertEqual((b.g.recoveries,b.g.heroCalls,b.g.fultonGrade),(0,0,1))
                self.assertEqual(b.g.outgoing,tag+'|')
    def test_mortars_and_aa_mixed_drops(self):
        for east in (3601635493,-693331803):
            a,b=Client(1,retail=True),Client(0,retail=True)
            for num,resource in ((7,1187982616),(8,east),(9,20562949),(0,1845465265),(1,-2086968380),(6,999)):
                a.native(num,resource)
            b.read(a)
            for p in (a,b):
                self.assertCountEqual(p.g.awards.values(),['RESOURCE_ID_'+x for x in
                    ['MORTAR_NORMAL','ANTI_AIR_GATLING_GUN_EAST','ANTI_AIR_GATLING_GUN_WEST','EMPLACEMENT_GUN_EAST','EMPLACEMENT_GUN_WEST']])
            self.assertEqual((len(b.g.containers),len(b.g.hidden)),(1,6))
    def test_late_and_early_native_delivery(self):
        for first in (True,False):
            a,b=Client(1),Client(0)
            a.native(5,999)
            if first:b.native(5,999,sender=1)
            b.read(a)
            if not first:b.native(5,999,sender=1)
            b.native(5,999,sender=0)
            b.tick(10)
            self.assertEqual((len(b.g.containers),len(b.g.hidden)),(1,1))
            self.assertEqual(b.g.outgoing,tag+'|')
    def test_unloaded_chunk_receives_and_rehides(self):
        a,b=Client(1),Client(0)
        b.g.ready=False
        a.native(6,None,reduced=1)
        a.native(8,3601635493)
        b.read(a)
        b.tick(14)
        self.assertEqual(len(b.g.containers),1)
        self.assertTrue(b.g.containers[1].reduceAmount)
        self.assertEqual(b.result(),(1,0))
        for i in [1,2]:
            b.g.ready=True
            b.tick(5)
            self.assertEqual(b.result(),(1,i*2))
            b.g.ready=False
            b.tick()
        self.assertEqual(len(b.g.containers),1)
    def test_hide_retry_does_not_repeat_award(self):
        a,b=Client(1),Client(0)
        a.native(5,999)
        b.g.hideFail=True
        b.read(a)
        self.assertEqual((len(b.g.containers),len(b.g.hidden)),(1,0))
        b.g.hideFail=False
        b.tick(5)
        self.assertEqual((len(b.g.containers),len(b.g.hidden)),(1,1))
    def test_terminal_failure_reserved(self):
        a,b=Client(1),Client(0)
        a.native(6,999)
        b.g.terminalFail=True
        b.read(a)
        b.g.terminalFail=False
        b.tick(12)
        self.assertEqual((len(b.g.containers),len(b.g.hidden)),(1,0))
    def test_failure_unconfirmed_and_disabled(self):
        for mode in ('failed','skipped','reversed','incomplete','unpaired'):
            a,b=Client(1),Client(0)
            if mode=='failed':
                probe.event(a.g,'FultonFailedEnd',a.g.first+5,None,None,1)
                a.finish(5)
            elif mode=='skipped':
                a.g.mvars.trm_isSkipAddResourceToTempBuffer=True
                a.native(5,999)
            elif mode=='unpaired':
                a.g.memberCount=1
                a.native(5,999)
                a.g.memberCount=2
            else:
                if mode=='reversed':a.finish(5)
                a.native(5,999,both=False)
            b.read(a)
            self.assertEqual((len(b.g.containers),len(b.g.hidden)),(0,0),mode)
    def test_wait_for_valid_state(self):
        for mode in ('closed','skip','cutscene','fob','id','unsupported','other_run','missing'):
            a,b=Client(1),Client(0)
            a.native(5,999)
            if mode=='closed':b.g.mvars.duoClosing=True
            if mode=='skip':b.g.mvars.trm_isSkipAddResourceToTempBuffer=True
            if mode=='cutscene':b.g.cutscene=True
            if mode=='fob':b.g.fob=True
            if mode=='id':b.g.wrongId=True
            if mode=='unsupported':b.g.TppTerminal.OnFultonContainer=None
            if mode=='other_run':b.g.TppMission.duoDeployment='00'+tag
            if mode=='missing':b.g.mvars.gim_identifierTable=None
            b.read(a)
            b.tick(10)
            self.assertEqual((len(b.g.containers),len(b.g.hidden)),(0,0),mode)
    def test_story_quest_and_untrusted_inputs(self):
        a,b=Client(1),Client(0)
        for i in (10,11,12):a.native(i,999)
        b.read(a)
        self.assertEqual(a.g.outgoing,tag+'|')
        b.vm.execute("mvars.gim_questTargetList={{gimmickId='bridge_cntn001'}}")
        for payload in ('Clab_cntn001;','Rlab_cntn002;','Cmission_prop;','Cbridge_cntn001;','Rfield_gun001;',
                        'Mbridge_aa001;','Bbridge_mortar001;','Ebridge_cntn002;','CcommFacility_cntn001;',
                        'Rbridge_cntn002;Cbridge_cntn002;','Cbridge_cntn002;999999;','Cbridge_cntn002;BAD','C../other;'):
            b.g.incoming=tag+'|'+payload
            b.tick(4)
            self.assertEqual((len(b.g.containers),len(b.g.awards),len(b.g.hidden)),(0,0,0),payload)
    def test_partial_local_pair_resolved_by_delivery(self):
        a,b=Client(1),Client(0)
        a.native(6,999,reduced=1)
        b.native(6,999,both=False)
        b.read(a)
        self.assertFalse(len(b.g.containers))
        b.tick(8)
        b.finish(6,sender=1,reduced=1)
        self.assertEqual((len(b.g.containers),len(b.g.hidden)),(1,1))
    def test_derived_dispatch_and_immediate_publish(self):
        a,b=Client(1,retail=True),Client(0,retail=True)
        a.vm.execute("""
            TppScriptVars={}; ScriptBlock={}
            Mission={GetCurrentMessageResendCount=function() return 1 end}
            TppDefine.MESSAGE_GENERATION={}
            TppDefine.DEFAULT_MESSAGE_GENERATION=0
            Time={GetRawElapsedTimeSinceStartUp=function() return 3 end}
            Tpp._requireList={'TppTerminal'}
        """)
        a.g.TppMain=a.vm.execute((here/'sim/moddata/standalone/TppMain.lua').read_text('utf-8-sig'))
        a.g.TppMain.SetMessageFunction(a.vm.table())
        a.g.TppMain.OnMessage(None,'GameObject','Fulton',a.g.first+5,103,911,None)
        self.assertNotIn('bridge_cntn001',a.g.outgoing)
        a.g.TppMain.OnMessage(None,'GameObject','FultonInfo',a.g.first+5,1,1)
        self.assertIn('Rbridge_cntn001;',a.g.outgoing)
        b.read(a)
        self.assertTrue(b.g.containers[1].reduceAmount)
        self.assertEqual(len(b.g.hidden),1)
    def test_all_known_stage_resource_names(self):
        raw=(src/'basebuild/cr-assembly/00_dat/2a707b8155b1d.lua').read_text('utf-8-sig')
        names=re.findall(r'gimmickName="([^"]+)"',raw)
        self.assertEqual(len(set(names)),115)
        slots=gear.split('local slots={',1)[1].split('}',1)[0]
        whitelist={f'{area}_cntn{i:03}' for area,count in re.findall(r'(\w+)=(\d+)',slots)
                   for i in range(1,int(count)+1)}
        self.assertEqual(whitelist,set(names))
        for name in names:
            self.assertRegex(name,r'^[A-Za-z0-9_]+_cntn\d{3}$')
            self.assertNotIn(name,('lab_cntn001','lab_cntn002'))
            self.assertLessEqual(len(name),50)

class TestDuo(unittest.TestCase):
    def test_native_dispatch(self):
        a,b=Client(0),Client(1)
        main=(here/'sim/moddata/standalone/TppMain.lua').read_text('utf-8-sig')
        a.vm.execute("""
        TppScriptVars={}; ScriptBlock={}
        Mission={ GetCurrentMessageResendCount=function() return 1 end }
        TppDefine.MESSAGE_GENERATION={}
        TppDefine.DEFAULT_MESSAGE_GENERATION=0
        Tpp._requireList={'TppTerminal'}
        """)
        a.g.TppMain=a.vm.execute(main)
        a.g.TppMain.SetMessageFunction(a.vm.table())
        a.g.TppMain.OnMessage(None,'GameObject','Fulton',a.g.first,98,911,1845465265)
        a.g.TppMain.OnMessage(None,'GameObject','FultonInfo',a.g.first,0,0,0)
        b.read(a)
        self.assertEqual((a.result(),b.result()),((1,0),(1,1)))
    def test_reconnect_after_results(self):
        a=Client(1)
        src=(here/'sim/moddata/standalone/TppMission.lua').read_text('utf-8-sig')
        pos=src.index('function e.DynamiteLobbyUpdate()')
        a.vm.execute('local e=TppMission\n'+src[pos:src.index('\nend',pos)+4])
        a.vm.execute('''Dynamite.LobbyUpdate=function() return 0 end
          TppMission.DYN_LOBBY_MESSAGES={}
          Time={GetRawElapsedTimeSinceStartUp=function() return 115 end}
          TppMission.dyn_hostReadyAt=101
          Dynamite.IsLobbyClient=function() error("retry after mission completion") end
          Dynamite.SetLobbyReady=function() error("stale ready flag") end
          mvars.duoClosing=true
          TppMission.DynamiteLobbyUpdate()
          mvars.duoClosing=nil
          svars.mis_isDefiniteMissionClear=true
          TppMission.DynamiteLobbyUpdate()''')
    def test_syntax(self):
        v=LuaRuntime()
        files=list((here/'sim/moddata').rglob('*.lua'))
        self.assertEqual(sum(f.name.startswith('s') and f.name.endswith('_sequence.lua') for f in files),35)
        for f in files:
            s=f.read_text('utf-8-sig')
            v.compile(s,name=f.name)
            if f.name.startswith('s') and f.name.endswith('_sequence.lua'):
                self.assertEqual(s.count('TppMission.DuoSessionNotice('),2)
    def test_both_directions(self):
        for role in [0,1]:
            a,b=Client(role),Client(1-role)
            a.native()
            b.read(a)
            self.assertEqual(a.result(),(1,0))
            self.assertEqual(b.result(),(1,1))
            self.assertEqual(b.g.hidden[1],'aafgh')
            self.assertEqual(b.g.awards[1],'RESOURCE_ID_EMPLACEMENT_GUN_EAST')
            b.native(1,2207998916)
            a.read(b)
            self.assertEqual(a.result(),(2,1))
            self.assertEqual(a.g.awards[2],'RESOURCE_ID_EMPLACEMENT_GUN_WEST')
    def test_delayed_game_event(self):
        a,b=Client(0),Client(1)
        a.native()
        b.read(a)
        b.native(sender=0)
        b.native(sender=1)
        b.tick(40)
        a.read(b)
        self.assertEqual((a.result(),b.result()),((1,0),(1,1)))
    def test_race(self):
        a,b=Client(0),Client(1)
        a.native()
        b.native()
        b.read(a)
        a.read(b)
        self.assertEqual((a.result(),b.result()),((1,0),(1,0)))
    def test_native_in_flight(self):
        a,b=Client(0),Client(1)
        a.native()
        b.native(both=False)
        b.read(a)
        self.assertEqual(b.result(),(0,0))
        b.finish(0)
        b.tick()
        self.assertEqual(b.result(),(1,0))
    def test_loaded_later(self):
        a,b=Client(0),Client(1)
        a.native()
        b.g.ready=False
        b.read(a)
        b.tick(5)
        self.assertEqual(b.result(),(0,0))
        b.g.ready=True
        b.tick(8)
        b.g.ready=False
        b.tick()
        b.g.ready=True
        b.tick(3)
        self.assertEqual(b.result(),(1,2))
    def test_incomplete(self):
        a,b=Client(0),Client(1)
        a.native(both=False)
        b.read(a)
        self.assertEqual((a.result(),b.result()),((0,0),(0,0)))
    def test_reject_stale_malformed_wrong_type(self):
        b=Client(1)
        for packet in ['0'+tag+'|Efield_gun001;',tag+'|Eother_container;',tag+'|Emissing;',tag+'|Wfield_gun002;?',tag+'|Efield_gun001;Efield_gun001;',tag+'|W'+'x'*5000+';',tag+'|E../../test;',tag+'|Zfield_gun001;']:
            b.g.incoming=packet
            b.tick()
            self.assertEqual(b.result(),(0,0))
    def test_no_session(self):
        a,b=Client(0),Client(1)
        a.native()
        b.g.memberCount=1
        b.read(a)
        self.assertEqual(b.result(),(0,0))
        b.g.memberCount=2
        b.g.svars.mis_isDefiniteMissionClear=True
        b.tick()
        self.assertEqual(b.result(),(0,0))
    def test_non_machinegun(self):
        a=Client(0)
        probe.payload(a.g,11)
        probe.info(a.g,11,0)
        self.assertEqual(len(a.g.staff),1)
        self.assertEqual(a.result(),(0,0))
    def test_foreign_map(self):
        a,b=Client(0),Client(1)
        a.native(num=2,path=912,loc=98)
        b.read(a)
        self.assertEqual(b.g.hidden[1],'amafr')
    def test_exception_after_credit(self):
        a,b=Client(0),Client(1)
        a.native()
        b.g.terminalFail=True
        b.read(a)
        b.tick(30)
        self.assertEqual(b.result(),(1,0))
    def test_notification(self):
        b=Client(1)
        f=b.g.TppMission.DuoSessionNotice
        f('Host Player Disconnected!')
        b.g.svars.mis_isDefiniteMissionClear=True
        b.g.mvars.mis_isReserveMissionClear=True
        f('Host Player Disconnected!')
        f('Host Player Disconnected!')
        self.assertEqual(list(b.g.notices.values()),['Host Player Disconnected!','Mission complete. Co-op session ended.'])
    def test_random_lag(self):
        for seed in range(24):
            r=random.Random(seed)
            a,b=Client(0),Client(1)
            messages=[]
            for step in range(70):
                if step==0:a.native()
                if step==2:b.native(1,2207998916)
                for src,dst in [(a,b),(b,a)]:
                    src.tick()
                    if r.random()>.4:messages.append((step+r.randrange(0,9),dst,src.g.outgoing))
                for when,dst,value in messages:
                    if step==when:dst.g.incoming=value
            self.assertEqual((a.result(),b.result()),((2,1),(2,1)))
if __name__=='__main__': unittest.main(verbosity=2)
