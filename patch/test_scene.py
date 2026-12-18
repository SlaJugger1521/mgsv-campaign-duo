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
Dynamite.WarpToPartner=function() error("unexpected direct warp") end
TppPlayer.Warp=function(p)
    assert(p.fobRespawn and p.pos[2]==hostY and p.pos[3]==1802)
    countWarp()
    if failWarp then error('engine unavailable') end
    if p.pos[1]~=hostX then trail=trail+1 end
    if not stuck then guestX,guestY=p.pos[1],p.pos[2] end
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
rescue='p31_020010'
boss='p31_020030_000_final'
boss2='p31_020035_000_final'
class ForcePair(Pair):
    """Local reference game queue, real 06 demo names, separate clocks and player positions."""
    def __init__(self,code=10040):
        super().__init__(code)
        source=(here/'research/api/TppDemo.lua').read_text('utf-8-sig')
        def part(name):
            start=source.index('function this.'+name+'(')
            return source[start:source.index('\nend',start)+4]
        for vm,q in zip(self.engines,self.players):
            q.TppMission.DuoSceneReset()
            vm.execute('''
                local this=TppDemo
                local IsDemoPaused=DemoDaemon.IsDemoPaused
                local IsPlayingDemoId=function(id) return demo==id end
                local StrCode32=Fox.StrCode32
                InfCore={Log=function() end,PrintInspect=function() end}
                Ivars={forceDemoAllowAction={Is=noop},useSoldierForDemos={Is=noop}}
                TppRadio.Stop=noop
                GkEventTimerManager.IsTimerActive=function() return timer end
                mvars.dem_demoFuncs={}
                mvars.dem_demoFlags={}
                mvars.dem_playedList={}
                mvars.dem_invScdDemolist={}
                mvars.dem_invDemoList={}
                PlayerType={DD_MALE=3,DD_FEMALE=4}
                vars.playerType=1
                playCount,loadCount,releaseCount,taskCount,queuedCount=0,0,0,0,0
                guestX,guestY=4310,580
                Player.CanPlayDemo=function(i) return i==0 and not busy end
                DemoDaemon.FindDemoBody=function(id) return not missing end
                TppScriptBlock.GetCurrentPackListName=function() return currentBlock end
                TppScriptBlock.LoadDemoBlock=function(name)
                    assert(not host and mvars.duoSceneBlocks[name])
                    loadCount=loadCount+1
                    currentBlock=name
                end
                TppScriptBlock.RequestActivate=function(name) assert(name=="demo_block") end
                this.SetDemoTransform=function(name,info)
                    assert(name=='Demo_RescueHostage' and info.identifier=='demo_position' and info.locatorName=='demoPos_hosFort')
                    fort=true
                end
                this.PLAY_REQUEST_START_FUNC={missionStateCheck=function() return not reject end,
                    playerActionAllowed=function() return true end,demoBlockLoaded=function() return true end}
                this.PLAY_REQUEST_START_CHECK_FUNC={missionStateCheck=function() return nativeReady end,
                    playerActionAllowed=function() return not busy end,demoBlockLoaded=DemoDaemon.FindDemoBody}
                this.DisableGameStatusOnPlayRequest=function()
                    queuedCount=queuedCount+1
                    disabled=true
                end
                this.EnableGameStatus=function() disabled=false releaseCount=releaseCount+1 end
                function this._Play(name,id)
                    assert(not demo and not missing and not busy)
                    playCount=playCount+1
                    trigger("Play",id)
                end
                function request(name,block)
                    local funcs={onEnd=function() taskCount=taskCount+1 end}
                    return this.Play(name,funcs,{useDemoBlock=block})
                end
                function finish()
                    local name=mvars.dem_invDemoList[demo]
                    local funcs=mvars.dem_demoFuncs[name]
                    trigger("Finish",demo)
                    disabled=false
                    if funcs.onEnd then funcs.onEnd() end
                end
                function poll()
                    this.ProcessPlayRequest(mvars.demo_playRequestInfo.missionBlock)
                    this.ProcessPlayRequest(mvars.demo_playRequestInfo.demoBlock)
                end
            '''+'\n'.join(part(k) for k in ('Register','Play','AddPlayReqeustInfo','MakeNewPlayRequestInfo',
                'CanStartPlay','DeletePlayRequestInfo','ProcessPlayRequest')))
            data=vm.execute((here/'research/api/s10040_demo.lua').read_text('utf-8-sig'))
            if code!=10040:
                data=vm.eval('{demoList={Story="p41_081001"},demoBlockList={}}')
            q.TppDemo.Register(data.demoList)
            q.TppMain.SetMessageFunction(vm.table(demo=data))
        self.step()
    def step(self,count=1):
        for _ in range(count):
            for q in self.players:
                if q.poll:q.poll()
            super().step()
    def end_pair(self):
        for q in self.players:q.finish()
        self.step(100)
        self.assert_ok()
    def logs(self):
        return [list(q.notes.values()) for q in self.players]

class TestForced(unittest.TestCase):
    def test_ep06_host_only_rescue_long_range(self):
        for fort,dist in [(False,201),(True,3760)]:
            p=ForcePair()
            p.h.svars.isDemoArea2=fort
            p.g.guestX=p.g.hostX+dist
            if not fort:p.g.guestY=p.g.hostY
            self.assertTrue(p.h.request("Demo_RescueHostage",True))
            p.step(23)
            self.assertEqual((p.h.demo,p.g.demo),(rescue,rescue),p.logs())
            self.assertEqual(bool(p.g.fort),fort)
            self.assertTrue(p.h.hidden and p.g.hidden)
            self.assertTrue(any("paired " in s for s in p.logs()[0]),p.logs())
            self.assertEqual((p.g.queuedCount,p.g.warps),(1,0))
            p.end_pair()
            self.assertEqual((p.h.taskCount,p.g.taskCount,p.g.warps),(1,0,1))
            self.assertTrue(any("partner arrived" in s for s in p.logs()[0]),p.logs())
    def test_47_local_queues(self):
        for code in codes:
            if code==10040:continue
            p=ForcePair(code)
            p.h.request("Story",False)
            p.step(25)
            self.assertEqual((p.h.playCount,p.g.playCount),(1,1),(code,p.logs()))
            p.end_pair()
            self.assertEqual((p.g.warps,p.g.taskCount),(1,0))
    def test_delayed_load_and_handoff(self):
        p=ForcePair()
        p.g.missing=True
        p.h.request("Demo_RescueHostage",True)
        p.step(42)
        self.assertEqual((p.g.loadCount,p.g.queuedCount,p.h.playCount),(1,0,0),p.logs())
        p.g.missing=False
        p.step(14)
        self.assertEqual((p.h.demo,p.g.demo),(rescue,rescue),p.logs())
        p.h.finish()
        p.step(500)
        self.assertFalse(p.g.warps)
        p.g.finish()
        p.step(85)
        self.assertEqual(p.g.warps,1,p.logs())
        p.assert_ok()
    def test_missing_body_and_unavailable_states(self):
        for mode in ['missing','busy','menu','vehicle','gameover','reject','dead','wrongIndex','paused','unknown','inGame','pending','disabled']:
            p=ForcePair()
            if mode=='vehicle':p.g.vars.playerVehicleGameObjectId=1
            elif mode=='gameover':p.g.mvars.mis_isReserveGameOver=True
            elif mode=='dead':p.g.vars.playerLife=0
            elif mode=='unknown':p.g.mvars.dem_invDemoList[rescue]=None
            elif mode=='inGame':p.g.mvars.dem_demoFlags.Demo_RescueHostage=p.engines[1].table(isInGame=True)
            elif mode=='pending':p.g.mvars.demo_finishWaitRequestInfo[rescue]=True
            elif mode=='disabled':p.g.mvars.mis_missionStateIsNotInGame=True
            else:p.g[mode]=True
            p.h.request("Demo_RescueHostage",True)
            p.step(160)
            self.assertEqual((p.h.playCount,p.g.queuedCount,p.g.playCount,p.g.warps),(1,0,0,0),(mode,p.logs()))
            self.assertFalse(p.g.disabled or p.g.mvars.duoSceneError,(mode,p.logs()))
    def test_no_double_request_when_native_starts(self):
        p=ForcePair()
        p.h.request("Demo_RescueHostage",True)
        p.step(3)
        p.g.request("Demo_RescueHostage",True)
        p.step(26)
        self.assertEqual((p.g.playCount,p.g.queuedCount),(1,1))
        p.end_pair()
        self.assertEqual((p.g.taskCount,p.g.warps),(1,1))
    def test_cancellation_releases_only_unconsumed_request(self):
        for reason in ('timeout','disconnect','reset','superseded'):
            p=ForcePair()
            p.g.nativeReady=False
            p.h.request("Demo_RescueHostage",True)
            p.step(16)
            self.assertTrue(p.g.disabled,p.logs())
            if reason=='superseded':p.g.request("Demo_RescueHostage",True)
            if reason=='disconnect':p.g.partner=False
            if reason=='reset':p.g.TppMission.DuoSceneReset()
            p.step(145)
            self.assertEqual(bool(p.g.disabled),reason=='superseded',(reason,p.logs()))
            self.assertEqual(p.g.releaseCount,int(reason!='superseded'))
            self.assertFalse(p.g.warps or p.g.playCount or p.g.mvars.duoSceneError)
    def test_back_to_back_while_guest_far_behind(self):
        p=ForcePair()
        p.h.request("Demo_SkullFace",True)
        p.step(20)
        self.assertEqual(p.g.demo,boss)
        p.h.finish()
        p.h.request("Demo_SkullFace2",True)
        p.step(37)
        self.assertEqual(p.g.demo,boss)
        p.g.finish()
        p.step(29)
        self.assertEqual(p.g.demo,boss2,p.logs())
        self.assertFalse(p.g.warps)
        p.h.stage='Seq_Game_BossBattle'
        p.end_pair()
        self.assertEqual((p.g.warps,p.g.playCount,p.g.taskCount),(1,2,0),p.logs())
    def test_unconfirmed_warp_never_repeated_or_reported(self):
        p=ForcePair()
        p.g.stuck=True
        p.h.request("Demo_RescueHostage",True)
        p.step(20)
        p.end_pair()
        p.step(500)
        self.assertEqual(p.g.warps,1)
        self.assertFalse(any("partner arrived" in s for s in p.logs()[0]))
        self.assertTrue(any("arrival unconfirmed" in s for s in p.logs()[1]))
    def test_replayed_announcement_cannot_start(self):
        p=ForcePair()
        p.h.request("Demo_RescueHostage",True)
        p.step()
        old=dict(p.net[0])
        p.step(20)
        p.end_pair()
        for g in (p.g,ForcePair().g):
            g.readOther=old.get
            count=g.queuedCount
            for _ in range(190):
                g.now+=.1
                g.TppMission.DuoSceneTick()
                g.poll()
            self.assertEqual(g.queuedCount,count)
            self.assertFalse(g.demo or g.mvars.duoSceneError)
    def test_disconnect_before_gate(self):
        for reason in ('pick','left','host_cancel','offline','role'):
            p=ForcePair()
            p.g.nativeReady=False
            p.h.request('Demo_RescueHostage',True)
            p.step(12)
            self.assertTrue(p.g.disabled)
            if reason=='pick':p.g.TppMission.duoDeployment='9876543266,10040,3504079544,0,0'
            elif reason=='left':p.g.partner=False
            elif reason=='host_cancel':p.net[0].clear()
            elif reason=='offline':p.g.online=False
            else:p.g.host=True
            p.g.nativeReady=True
            p.g.poll()
            self.assertFalse(p.g.disabled or p.g.playCount,reason)
            self.assertEqual(p.g.releaseCount,1)
    def test_guest_trigger_under_loss_and_delay(self):
        for seed in range(12):
            p=ForcePair()
            rng=random.Random(seed)
            packets=[]
            clock=0
            for idx,q in enumerate(p.players):
                def send(k,v,j=idx):
                    if rng.random()>.13:
                        packets.append((clock+rng.randint(1,5),j,k,v))
                    return True
                q.Dynamite.SetLobbyMemberData=send
            p.h.request('Demo_RescueHostage',True)
            for clock in range(1,242):
                for t,j,k,v in packets:
                    if t==clock:p.net[j][k]=v
                if clock==95:
                    self.assertEqual((p.h.demo,p.g.demo),(rescue,rescue),(seed,p.logs()))
                    p.h.finish()
                if clock==102:p.g.finish()
                if clock<=102:self.assertEqual(p.g.warps,0)
                p.step()
            self.assertEqual((p.g.queuedCount,p.g.warps,p.g.taskCount),(1,1,0),(seed,p.logs()))
            p.assert_ok()
    def test_solo_missions_no_invites(self):
        for code in (10010,10030,10115,10280):
            p=ForcePair(code)
            p.h.request('Story',False)
            p.step(25)
            self.assertEqual((p.h.playCount,p.g.playCount,p.g.warps),(1,0,0))
            self.assertFalse(p.net[0] or p.net[1])
    def test_blocks_and_alias(self):
        for reason in ('finish','timeout','superseded'):
            p=ForcePair()
            p.g.currentBlock='Demo_SkullFace'
            p.g.missing=True
            p.h.request('Demo_RescueHostage',True)
            p.step(15)
            self.assertEqual(p.g.currentBlock,'Demo_AttackHostage1')
            if reason=='superseded':p.g.currentBlock='Demo_FindHoneyBee1'
            if reason=='finish':
                p.g.missing=False
                p.step(10)
                p.end_pair()
            else:p.step(130)
            self.assertEqual(p.g.currentBlock,'Demo_FindHoneyBee1' if reason=='superseded' else 'Demo_SkullFace',p.logs())
    def test_boss_timer_and_mask(self):
        source=next((here/'sim/moddata').rglob('s10040_sequence.lua')).read_text('utf-8-sig')
        for mode in ('entrance','timeout','existing'):
            p=ForcePair()
            vm=p.engines[1]
            vm.compile(source)
            binding=source[source.index('local enterBoss\n'):source.index('sequences.Seq_Game_MainGame = {')]
            start=source.index('rememberBossEntrance(function()')
            stop=source.index('\n\t\t\t\t},',start)
            vm.execute('''
                local this={CheckGetHoneyBee=function() return true end,ChangeWeatherForBoss=noop}
                Fox.Log=noop
                GkEventTimerManager.Start=function(name,t)
                    if name=="Timer_beforeDemo" then assert(t==3) timer=true end
                end
                TppEffectWeatherParameterMediator={StartAdditionalFogNearDistanceEnvelope=noop}
                PlayerPad={ALL=1,STICK_L=2,TRIGGER_L=3}
                Player.RequestToSetCameraFocalLengthAndDistance=noop
                Player.RequestToSetCameraRotation=noop
                Player.RequestToSetTargetStance=noop
                PlayerStance={STAND=1}
                maskCount,resetCount=0,0
                Player.SetPadMask=function() maskCount=maskCount+1 end
                Player.ResetPadMask=function() resetCount=resetCount+1 end
            '''+binding+source[start:stop]+'''
                mvars.duoSceneBoss=this.DuoBeginBossDemo
            ''')
            p.g.timer=mode=='existing'
            p.h.request('Demo_SkullFace',True)
            p.step(26)
            self.assertFalse(p.g.playCount or p.g.queuedCount,p.logs())
            self.assertEqual(p.g.maskCount,int(mode!='existing'),p.logs())
            p.g.timer=False
            if mode=='entrance':
                p.g.mvars.duoSceneMask=None
                p.g.stage='Seq_Demo_SkullFace'
                p.g.request('Demo_SkullFace',True)
                p.step(10)
                self.assertEqual((p.g.demo,p.h.demo),(boss,boss),p.logs())
                p.g.stage=p.h.stage='Seq_Game_BossBattle'
                p.end_pair()
                self.assertEqual((p.g.warps,p.g.taskCount),(1,1))
            else:
                p.step(80)
                self.assertEqual(p.g.resetCount,int(mode=='timeout'))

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
        # A guest can already have exchanged both tokens during the grace period.
        p.g.TppDemo.CanStartPlay('p31_010030')
        p.step(6)
        for x in p.players:self.assertTrue(x.TppDemo.CanStartPlay('p31_010030'))
    def test_gate_timeout_and_no_remote_play_when_unavailable(self):
        p=Pair()
        p.g.partner=False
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
        for key in ['menu','box','falling','carrying','prone','loading','pad','delivery','heli','vehicle','dead','wait','finish','mission','aborting','exfil','transition','invalid','outside']:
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
                    elif key=='outside':p.g.hostX=12000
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
        p.g.guestX=850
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
