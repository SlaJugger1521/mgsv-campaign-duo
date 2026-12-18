"""Offline integration of two game script environments. No Steam, rendering, saves or hooks."""
from pathlib import Path
import sys,re,random,unittest
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent/'turned'))
sys.argv.insert(1,str(here/'sim'))
from variants_tests import MODULES,LuaRuntime,ENGINE
codes=[int(k) for k in re.findall(r'\[(\d+)\]\s*=\s*true',MODULES['TppMain'].split('local duoMissions = {')[1].split('}')[0])]
EXTRA=r"""
vars.playerLife=500
vars.playerStamina=500
vars.playerVehicleGameObjectId=65535
GameObject.NULL_ID=65535
vars.playerRotY=57
Tpp.IsPlayerStatusNormal=function() return vars.playerLife>0 and vars.playerStamina>0 end
PlayerStatus={NORMAL_ACTION="normal",CARRY="carry",STAND="stand",SQUAT="squat"}
PlayerInfo={}
PlayerInfo.GetLocalPlayerIndex=function() if wrongIndex then return 0 end return host and 0 or 1 end
PlayerInfo.AndCheckStatus=function(q) return q[1]=="normal" and not falling or q[1]=="carry" and carrying end
PlayerInfo.OrCheckStatus=function(q) return not prone end
Player={IsVarsCurrentItemCBox=function() return box end}
TppUiCommand.IsMbDvcTerminalOpened=function() return menu end
stage="Seq_Game_MainGame"
TppSequence.GetCurrentSequenceName=function() return stage end
TppPlayer.IsDeliveryWarping=function() return delivery end
svars.seq_sequence=3
mvars.mis_missionStateIsNotInGame=false
mvars.dem_invScdDemolist={first="Story",second="Next",inGame="Comm"}
mvars.dem_invDemoList={p31_010030="Story",p31_010040="Next",p31_010050="Comm"}
mvars.dem_demoList={Story="p31_010030",Next="p31_010040",Comm="p31_010050"}
mvars.dem_demoFlags={Story={isSnakeOnly=true},Next={isSnakeOnly=true},Comm={isInGame=true}}
mvars.demo_playRequestInfo={missionBlock={},demoBlock={}}
mvars.demo_finishWaitRequestInfo={}
mvars.seq_demoSequneceList={}
nativeCalls,calls,events,warps,trail,hostX,guestX,hostY,guestY=0,0,0,0,0,550,588,267,267
notes={}
Dynamite.Log=function(t) table.insert(notes,t) end
Dynamite.HeliActionInfo=function(i) return heli or 0,0,0,0,PlayerInfo.GetLocalPlayerIndex() end
Dynamite.GetPlayerPosition=function(i)
  if broken then error("missing vector") end
  return {GetX=function() return i==0 and hostX or guestX end,
          GetY=function() return i==0 and hostY or guestY end,
          GetZ=function() return 1802 end}
end
function countWarp()
    assert(not host and not demo and not paused and not menu and not hidden and members==2)
    warps=warps+1
end
Dynamite.WarpToPartner=function()
    countWarp()
    if failWarp then error('engine unavailable') end
end
TppPlayer.Warp=function(p)
    assert(p.fobRespawn and p.pos[1]~=hostX and p.pos[2]==hostY and p.pos[3]==1802)
    countWarp()
    trail=trail+1
end
hidden=false
TppGameStatus.Set=function(owner,status)
   assert(owner=="CampaignDuoScene" and status=="S_INVISIBLE_UNRELATED_DEMO")
   hidden=true
end
TppGameStatus.Reset=function(owner,status)
   if status=="S_IS_ONLINE" then online=false return end
   assert(owner=="CampaignDuoScene" and status=="S_INVISIBLE_UNRELATED_DEMO")
   hidden=false
end
TppGameStatus.IsSet=function(owner,status)
   if status=="S_IS_ONLINE" then return online end
   if status=="S_IS_BLACK_LOADING" then return loading end
   if status=="S_DISABLE_PLAYER_PAD" then return pad end
   return false
end
TppDemo.CanStartPlay=function(id)
   nativeCalls=nativeCalls+1
   return not not nativeReady
end
nativeReady=true
native=TppDemo.CanStartPlay
DemoDaemon.IsDemoPlaying=function() return not not demo end
DemoDaemon.IsDemoPaused=function() return paused end
DemoDaemon.GetPlayingDemoId=function() return {demo or pausedId} end
TppDemo.IsNotPlayable=function() return (demo or paused) and demo~="p31_010050" end
function trigger(event,code)
    if event=="Play" then demo=mvars.dem_demoList[mvars.dem_invScdDemolist[code]] else demo=nil end
    TppMain.OnMessage(nil,'Demo',event,code)
end
Tpp._requireList={'TppDemo'}
TppDemo.OnMessage=function(c,msg,code) events=events+1 end
TppMain.SetMessageFunction({})
"""
class Pair:
    def __init__(self,code=10036):
        self.net=[{},{}]
        self.players=[]
        self.engines=[]
        for i in [0,1]:
            v=LuaRuntime(unpack_returned_tuples=True)
            g=v.globals()
            g.host=(i==0)
            g.writeMine=self.net[i].__setitem__;g.readOther=self.net[1-i].get
            lobby={}
            g.writeLobby=lobby.__setitem__;g.readLobby=lobby.get
            v.execute(ENGINE)
            for name,src in MODULES.items():g[name]=v.execute(src,name=name)
            g.vars.missionCode=code
            g.TppMission.duoDeployment=f"9876543210,{code},3504079544,0,0"
            g.now=100+i*1500
            g.online=True
            v.execute(EXTRA)
            self.engines.append(v)
            self.players.append(g)
        self.h,self.g=self.players
        self.step()
    def step(self,count=1):
        for f in range(count):
            for p in self.players:
                p.now+=.10
                p.TppMission.DuoSceneTick()
    def event(self,name,key="first"):
        for p in self.players:p.trigger(name,key)
    def watch(self):
        self.event('Play')
        self.step(14)
        self.event('Finish')
    def assert_ok(self):
        for player in self.players:
            assert not player.mvars.duoSceneError and not player.hidden and (not player.host or player.warps==0),list(player.notes.values())
class TestScenes(unittest.TestCase):
    def test_ep06_native_queue_and_double_scene(self):
        source=(here/'research/api/TppDemo.lua').read_text('utf-8-sig')
        def part(name):
            start=source.index('function this.'+name+'(')
            return source[start:source.index('\nend',start)+4]
        p=Pair(10040)
        for vm,q in zip(p.engines,p.players):
            q.TppMission.DuoSceneReset()
            vm.execute('''
                local this=TppDemo
                InfCore={Log=function() end,PrintInspect=function() end}
                local IsDemoPaused=DemoDaemon.IsDemoPaused
                local IsPlayingDemoId=function(id) return demo==id end
                this.PLAY_REQUEST_START_CHECK_FUNC={missionStateCheck=function() return nativeReady end}
                function this._Play(name,id)
                    trigger('Play',name=='Story' and 'first' or 'second')
                end
                function request(code)
                    mvars.demo_playRequestInfo.missionBlock[code]={missionStateCheck=false}
                end
                function poll() this.ProcessPlayRequest(mvars.demo_playRequestInfo.missionBlock) end
            '''+'\n'.join(part(k) for k in ('CanStartPlay','DeletePlayRequestInfo','ProcessPlayRequest')))
        for i,k in enumerate(['first','second']):
            for q in p.players:q.stage='Seq_Demo_SkullFace'+('2' if i else '')
            p.step()
            for q in p.players:q.request('p31_010040' if i else 'p31_010030')
            p.g.nativeReady=False
            for _ in range(7):
                p.h.poll();p.g.poll();p.step()
            self.assertFalse(p.h.demo or p.g.demo)
            p.g.nativeReady=True
            for _ in range(16):
                p.h.poll();p.g.poll();p.step()
            self.assertTrue(p.h.hidden and p.g.hidden)
            p.event('Finish',k)
            p.step(10)
            self.assertFalse(p.g.warps)
        for q in p.players:q.stage='Seq_Game_BossBattle'
        p.step(75)
        p.assert_ok()
        self.assertEqual(p.g.warps,1)
    def test_all_47(self):
        self.assertEqual(len(set(codes)),47)
        for code in codes:
            with self.subTest(code=code):
                p=Pair(code)
                p.event("Play");p.step(16)
                self.assertTrue(p.h.hidden and p.g.hidden)
                p.event("Finish");p.step(100)
                p.assert_ok()
                self.assertEqual(p.h.events,2)
                self.assertEqual(p.g.events,2)
                self.assertEqual(p.g.warps,1,list(p.g.notes.values()))
    def test_unchanged(self):
        for code in [10010,10030,10115,10280,11115,30010,40010,50050]:
            p=Pair(code);p.watch();p.step(60)
            self.assertEqual(p.g.warps,0)
            self.assertFalse(p.g.hidden or p.h.hidden)
            self.assertFalse(p.net[0] or p.net[1])
    def test_real_request_gate(self):
        p=Pair()
        p.h.nativeReady=False
        self.assertFalse(p.h.TppDemo.CanStartPlay('p31_010030'))
        self.assertFalse(p.net[0])
        p.h.nativeReady=True
        self.assertFalse(p.h.TppDemo.CanStartPlay('p31_010030'))
        p.step(4)
        self.assertFalse(p.g.TppDemo.CanStartPlay('p31_010030'))
        p.step(6)
        for x in p.players:self.assertTrue(x.TppDemo.CanStartPlay('p31_010030'))
    def test_gate_timeout_and_no_remote_play(self):
        p=Pair()
        self.assertFalse(p.h.TppDemo.CanStartPlay('p31_010030'))
        p.step(27)
        self.assertTrue(p.h.TppDemo.CanStartPlay('p31_010030'))
        p.h.trigger("Play","first");p.step(25)
        p.h.trigger("Finish","first");p.step(340)
        self.assertEqual(p.g.events,0)
        self.assertFalse(p.g.warps or p.g.hidden or p.h.hidden)
    def test_registered_only(self):
        p=Pair()
        self.assertTrue(p.g.TppDemo.CanStartPlay('p31_010050'))
        self.assertTrue(p.g.TppDemo.CanStartPlay('unknown'))
        p.event("Play","inGame");p.step(17)
        self.assertFalse(p.h.hidden or p.g.hidden)
        p.event("Finish","inGame");p.step(54)
        self.assertEqual(p.g.warps,0)
    def test_paused_and_skipped(self):
        p=Pair()
        p.event('Play');p.step(10)
        p.h.trigger('Skip','first')
        p.g.pausedId=p.g.demo;p.g.demo=None;p.g.paused=True
        p.step(100)
        self.assertFalse(p.h.hidden or p.g.warps)
        self.assertTrue(p.g.hidden)
        p.g.paused=False
        p.g.trigger('Finish','first')
        p.step(80)
        p.assert_ok()
        self.assertEqual(p.g.warps,1)
    def test_interrupt_and_termination(self):
        for which in ['Interrupt','Disable','terminate','reset','left']:
            p=Pair()
            p.event("Play");p.step(16)
            for q in p.players:
                if which=='terminate':q.terminate()
                elif which=='reset':q.TppMission.DuoSceneReset()
                elif which=='left':q.partner=False
                else:q.trigger(which,'first')
            p.step(3 if which!='reset' else 0)
            p.assert_ok()
            self.assertEqual(p.g.warps,0)
    def test_mismatch_and_old_round(self):
        for k in ('second','round','role','members','other','index'):
            p=Pair()
            if k=='round':p.g.TppMission.duoDeployment='9876543211,10036,3504079544,0,0'
            if k=='role':p.g.host=True
            if k=='members':p.g.members=1
            if k=='other':p.g.stage='Seq_Game_Escape'
            if k=='index':p.g.wrongIndex=True
            p.h.trigger('Play','first');p.g.trigger('Play','second' if k=='second' else 'first')
            p.step(10)
            p.h.trigger('Finish','first');p.g.trigger('Finish','second' if k=='second' else 'first')
            p.step(340)
            self.assertEqual(p.g.warps,0,k)
    def test_on_foot_guards(self):
        for key in ['menu','box','falling','carrying','prone','loading','pad','delivery','heli','vehicle','dead','wait','finish','mission','aborting','exfil','transition','distance','invalid']:
            for side in [0,1]:
                with self.subTest(cause=key,client=side):
                    p=Pair()
                    p.watch()
                    g=p.players[side]
                    if key=='vehicle':g.vars.playerVehicleGameObjectId=324
                    elif key=='dead':g.vars.playerLife=0
                    elif key=='finish':g.mvars.demo_finishWaitRequestInfo['p31_010030']=True
                    elif key=='wait':g.mvars.dem_enableWaitBlockLoadOnDemoSkip=True
                    elif key=='transition':g.mvars.mis_missionStateIsNotInGame=True
                    elif key=='mission':g.svars.mis_isDefiniteMissionClear=True
                    elif key=='aborting':g.mvars.mis_isAborting=True
                    elif key=='exfil':g.mvars.dyn_exfilSent=True
                    elif key=='distance':p.g.hostX=4200
                    elif key=='invalid':p.g.hostY=float('nan')
                    else:g[key]=True
                    p.step(92)
                    self.assertEqual(p.g.warps,0)
    def test_fallback_detection_and_dynamic_phases(self):
        p=Pair()
        for g in p.players:g.demo='p31_010030'
        p.step(15)
        self.assertTrue(p.g.hidden)
        for g in p.players:g.demo=None;g.stage='Seq_Demo_Finish'
        p.step(35)
        self.assertFalse(p.h.hidden or p.g.hidden or p.g.warps)
        for g in p.players:g.stage='Seq_Game_ZoomTutorial'
        p.step(65)
        self.assertFalse(p.g.warps)
        for g in p.players:g.stage='Seq_Game_RescueMiller'
        p.step(60)
        self.assertEqual(p.g.warps,1)
    def test_host_vacated_spot(self):
        p=Pair();p.watch()
        for f in range(71):
            p.g.hostX+=.23
            p.step()
        self.assertEqual((p.g.trail,p.g.warps,p.h.warps),(1,1,0))
    def test_nearby_no_warp(self):
        p=Pair();p.g.guestX=552;p.watch();p.step(110)
        self.assertEqual(p.g.warps,0)
    def test_chain(self):
        p=Pair()
        p.watch();p.step(4)
        p.event("Play","second");p.step(26)
        self.assertEqual(p.g.warps,0)
        p.event("Finish","second");p.step(97)
        self.assertEqual(p.g.warps,1)
        p.watch();p.step(80)
        self.assertEqual(p.g.warps,2)
    def test_stale_ready(self):
        p=Pair();p.watch();p.step(17)
        p.h.Dynamite.SetLobbyMemberData=lambda *a:True
        p.step(86)
        self.assertEqual(p.g.warps,0)
    def test_engine_error_releases_flag(self):
        p=Pair();p.g.failWarp=True;p.watch();p.step(130)
        self.assertEqual(p.g.warps,1)
        self.assertFalse(p.g.hidden)
    def test_random_lag(self):
        for seed in range(20):
            r=random.Random(seed)
            p=Pair()
            messages=[]
            for j,g in enumerate(p.players):
                def tx(k,v,j=j):
                    if r.random()>.15:
                        messages.append((clock+r.randint(0,6),j,k,v))
                    return True
                g.Dynamite.SetLobbyMemberData=tx
            clock=0
            p.event('Play')
            for clock in range(220):
                if clock==14:p.h.trigger('Finish','first')
                if clock==26:p.g.trigger('Finish','first')
                for t,j,k,v in messages:
                    if t==clock:p.net[j][k]=v
                p.step()
                if clock<=26:self.assertEqual(p.g.warps,0)
            self.assertEqual(p.g.warps,1,(seed,list(p.g.notes.values())))
            p.assert_ok()
if __name__=='__main__':unittest.main(verbosity=2)
