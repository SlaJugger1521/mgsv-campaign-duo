"""Verify the guest/host Lua glue. Engine commands, streaming and animations are simulated."""
from test_scene import Pair
import unittest

DRIVE=r"""
Vehicle={type={EASTERN_LIGHT_VEHICLE=11,WESTERN_LIGHT_VEHICLE=12,EASTERN_TRUCK=13}}
local own=100
local temp=105
local null=GameObject.NULL_ID
local name="duo_sortie_lv"
model=11
relief=host
loc={500,300,100}
vars.playerPosX,vars.playerPosY,vars.playerPosZ=502,300,100
vars.playerRotY=66
Vector3=function(x,y,z) return {x,y,z} end
Tpp.IsVehicle=function(id) return id==own or id==temp end
GameObject.GetGameObjectIdByIndex=function(t,i)
    assert(t=="TppVehicle2" and i==0)
    return own
end
GameObject.DoesGameObjectExistWithTypeName=function(t) return t=="TppVehicle2" and not noPool end
GameObject.GetGameObjectId=function(t,n)
    assert(t=="TppVehicle2" and n==name)
    return proxy or null
end
spawns,removed,updates,starts,motionStops,fixes,awards=0,0,0,0,0,0,0
GameObject.SendCommand=function(receiver,c)
    if c.id=="Spawn" then
        assert(not host and not relief and receiver.type=="TppVehicle2" and not proxy)
        assert(c.name==name and c.index==nil and not c.locator)
        spawns=spawns+1
        if reject then return false end
        proxy=badslot and own or temp
        model=c.type
        loc=c.position
        return true
    end
    assert(receiver==own or receiver==proxy)
    if c.id=="IsAlive" then return (receiver==own and relief) or (proxy~=nil and receiver==proxy) end
    if c.id=="GetVehicleType" then return model end
    if c.id=="GetRiderId" then
        if unknown then return nil end
        return {host and vars.playerVehicleGameObjectId==own and 0 or null,null,occupied and 16 or null,null}
    end
    if c.id=="GetPosition" then return loc end
    if c.id=="SetPosition" then
        assert(not host and receiver==temp and not occupied)
        loc=c.position
        updates=updates+1
        if fixed then vars.playerPosX,vars.playerPosY,vars.playerPosZ=loc[1],loc[2],loc[3] end
        return true
    end
    if c.id=="Despawn" then
        assert(not host and receiver==proxy and not occupied and vars.playerVehicleGameObjectId~=proxy)
        if not keepClone then proxy=nil end
        removed=removed+1
        return true
    end
    error("unexpected command "..c.id)
end
TppTerminal.OnFultonVehicle=function(id) awards=awards+1 end
PlayerPad={ZOOM_CHANGE=128,UP=2048,LEFT=8192,RIGHT=16384,DOWN=4096,ACTION=32}
PlayerVars={scannedButtonsDirect=0}
bit.band=function(a,b) return a%(2*b)>=b and b or 0 end
Player.RequestToPlayDirectMotion=function(v)
    assert(not host and not occupied and proxy==temp)
    assert(v[1]=="duoJeepPassenger" and v[2][3]==name and v[3][3]==name)
    assert(v[3][1]=="stateDirectPlayRideRearLeftSeatOnVehicle" and v[3][4]=="CNP_ppos_c")
    starts=starts+1
end
Player.RequestToStopDirectMotion=function() motionStops=motionStops+1 end
Player.FixMotionToDefaultOnOkbVehicle=function(enabled) fixed=enabled fixes=fixes+1 end
function signal(stage,finished,motion)
    TppMain.OnMessage(nil,"Player","DirectMotion",motion or "duoJeepPassenger",stage,finished or 0)
end
"""

class Cars(Pair):
    def __init__(self,code=10036):
        super().__init__(code)
        for vm in self.engines: vm.execute(DRIVE)
    def drive(self,n=1):
        for _ in range(n):
            for p in self.players:
                p.now+=.10
                p.TppMission.DuoJeepTick()
                assert not p.mvars.duoJeepError,list(p.notes.values())
        assert self.h.spawns==self.h.updates==self.h.starts==0
    def key(self,value=128):
        self.g.PlayerVars.scannedButtonsDirect=value
        self.drive(9)
        self.g.PlayerVars.scannedButtonsDirect=0
        self.drive(2)
    def park(self):
        self.drive(18)
        self.h.vars.playerVehicleGameObjectId=100
        self.drive(22)
    def board(self):
        self.park()
        self.key()
        assert self.g.starts==1,list(self.g.notes.values())
        self.g.signal("PlayEnd")
        self.drive(3)
        assert self.g.fixed,list(self.g.notes.values())

class TestJeep(unittest.TestCase):
    def test_select_sortie_both_variants(self):
        for code in (10036,10040):
            for model in (11,12):
                p=Cars(code)
                p.h.model=model
                p.park()
                self.assertEqual((p.g.spawns,p.g.model,p.g.proxy),(1,model,105))
                self.assertEqual(p.g.starts,0)
                p.drive(80)
                self.assertEqual(p.g.spawns,1)
    def test_prepare_packs_only_for_guest(self):
        p=Cars()
        for q in p.players:
            data=list(q.packsFor(10036).values())
            self.assertEqual(data.count("EAST_LV"),1)
            self.assertEqual(data.count("WEST_LV"),0 if q.host else 1)
        p.g.TppMission.duoDeployment=None
        self.assertNotIn("WEST_LV",p.g.packsFor(10036).values())
    def test_ride_and_exit(self):
        p=Cars()
        p.board()
        self.assertTrue(any("guest on" in t for t in p.h.notes.values()))
        for _ in range(90):
            p.h.loc[1]+=1.0
            p.drive()
        self.assertLess(abs(p.h.loc[1]-p.g.loc[1]),4)
        self.assertLess(abs(p.h.loc[1]-p.g.vars.playerPosX),4)
        self.assertTrue(p.g.fixed)
        p.key()
        self.assertEqual((p.g.fixed,p.g.motionStops,p.g.starts),(False,1,1))
        p.drive(5)
        self.assertEqual(p.g.warps,0)
    def test_no_automatic_passenger_and_no_hotkey_conflicts(self):
        p=Cars()
        p.drive(22)
        p.key()
        self.assertEqual(p.g.starts,0)
        p.park()
        for chord in (32,2048,4096,8192,16384):
            p.key(128+chord)
        self.assertEqual(p.g.starts,0)
        p.g.PlayerVars.scannedButtonsDirect=128
        p.drive(18)
        self.assertEqual(p.g.starts,1)
        p.g.signal("PlayEnd")
        p.drive(20)
        self.assertTrue(p.g.fixed)
        p.g.PlayerVars.scannedButtonsDirect=0
        p.drive()
        p.key()
        self.assertFalse(p.g.fixed)
    def test_fail_closed(self):
        for reason in ('noPool','truck','no_car','solo','pick','othercar','guest_heli','offline','dead','collision','far'):
            p=Cars(10030 if reason=='solo' else 10036)
            if reason=='truck':p.h.model=13
            if reason=='no_car':p.h.relief=False
            if reason=='pick':p.g.TppMission.duoDeployment='9876543211,10036,3504079544,0,0'
            if reason=='othercar':p.g.relief=True
            if reason=='guest_heli':p.g.heli=3
            if reason=='offline':p.g.online=False
            if reason=='dead':p.g.vars.playerLife=0
            if reason=='noPool':p.g.noPool=True
            if reason=='collision':p.g.proxy=105
            if reason=='far':p.g.vars.playerPosX=800
            p.park()
            p.key()
            self.assertEqual((p.g.spawns,p.g.starts,p.g.removed,p.g.updates),(0,0,0,0),reason)
    def test_not_while_moving_or_unavailable(self):
        for reason in ('walk','seat','busy','menu','carry','prone','occupied','loading','pad','native','transport','unknown'):
            p=Cars()
            p.park()
            if reason=='seat':p.h.occupied=True
            if reason=='carry':p.g.carrying=True
            if reason=='busy':p.g.falling=True
            if reason=='transport':p.g.vars.playerVehicleGameObjectId=95
            if reason=='native':p.g.vars.playerVehicleGameObjectId=105
            if reason in ('occupied','menu','prone','loading','pad','unknown'):p.g[reason]=True
            p.drive(12)
            if reason=='walk':p.g.vars.playerPosX=512
            p.key()
            self.assertEqual(p.g.starts,0,reason)
        p=Cars()
        p.park()
        p.g.PlayerVars.scannedButtonsDirect=128
        for _ in range(30):
            p.h.loc[1]+=.8
            p.g.vars.playerPosX=p.h.loc[1]
            p.drive()
        self.assertEqual(p.g.starts,0)
    def test_motion_timeout(self):
        p=Cars()
        p.park()
        p.key()
        p.drive(60)
        self.assertEqual((p.g.starts,p.g.motionStops),(1,1))
        p.g.signal('PlayEnd')
        self.assertFalse(p.g.fixed)
    def test_cleanup(self):
        for reason in ('gone','driver','hostage','end','replaced','demo','disconnect','abort','clear','dead','reset','stale','terminate'):
            p=Cars()
            p.board()
            if reason=='gone':p.h.relief=False
            elif reason=='driver':p.h.vars.playerVehicleGameObjectId=65535
            elif reason=='hostage':p.h.occupied=True
            elif reason=='end':p.g.signal('End',1)
            elif reason=='replaced':p.g.signal('Start',0,'scriptedOther')
            elif reason=='demo':p.g.demo='p31_010030'
            elif reason=='disconnect':p.g.partner=False
            elif reason=='abort':p.g.mvars.mis_isAborting=True
            elif reason=='clear':p.g.svars.mis_isDefiniteMissionClear=True
            elif reason=='dead':p.g.vars.playerLife=0
            elif reason=='reset':p.g.TppMission.DuoJeepReset()
            elif reason=='stale':p.h.Dynamite.SetLobbyMemberData=lambda *args:True
            elif reason=='terminate':p.g.terminate()
            p.drive(40)
            self.assertFalse(p.g.fixed,reason)
            self.assertEqual(p.g.motionStops,int(reason not in ('replaced','end')),reason)
    def test_no_recovery_of_copy(self):
        p=Cars()
        p.park()
        p.g.TppTerminal.OnFultonVehicle(105)
        self.assertEqual(p.g.awards,0)
        p.g.TppTerminal.OnFultonVehicle(102)
        self.assertEqual(p.g.awards,1)
        p.g.proxy=None
        p.g.TppTerminal.OnFultonVehicle(105)
        self.assertEqual(p.g.awards,2)
    def test_no_second_jeep_or_slot_zero_takeover(self):
        for reason in ('badslot','reject'):
            p=Cars()
            p.g[reason]=True
            p.drive(160)
            p.key()
            self.assertEqual((p.g.spawns,p.g.starts,p.g.updates),(1,0,0))
            self.assertIsNone(p.g.proxy)
        p=Cars()
        p.g.badslot=True
        p.g.keepClone=True
        p.drive(30)
        self.assertTrue(p.g.TppMission.DuoJeepBlocksSave(False))
        p.g.TppTerminal.OnFultonVehicle(100)
        self.assertEqual(p.g.awards,0)
    def test_occupied_cleanup_and_later_arrival(self):
        p=Cars()
        p.park()
        p.g.occupied=True
        p.h.relief=False
        p.drive(22)
        self.assertEqual(p.g.removed,0)
        p.g.occupied=False
        p.drive(20)
        self.assertEqual(p.g.removed,1)
    def test_untrusted_or_stale_lobby(self):
        p=Cars()
        g=p.g
        tag=g.TppMission.duoDeployment+"|"
        p.h.Dynamite.SetLobbyMemberData=lambda *args:True
        for pkt in ('H|44|1|E|D|50000|30000|10000|0','H|33|1|X|D|50000|30000|10000|0','G|77|ready',
                    'H|44|2|E|D|555555555|30000|10000|0','H|44|2|E|D|50000|30000|10000|9000','x'*800):
            p.net[0]['duo_jeep1']=tag+pkt
            p.drive(15)
        self.assertEqual(g.spawns,0)
        for i in range(1,5):
            p.net[0]['duo_jeep1']=tag+f'H|55|{i}|E|D|50000|30000|10000|0'
            p.drive(4)
        self.assertEqual(g.spawns,1)
        self.assertEqual(g.starts,0)
    def test_reacquire_after_pause(self):
        p=Cars()
        p.park()
        p.g.demo='p31_010030'
        p.drive(15)
        p.h.loc[1]=760
        p.g.vars.playerPosX=762
        p.drive(40)
        p.g.demo=None
        p.drive(50)
        self.assertLess(abs(p.g.loc[1]-760),1)
        self.assertEqual(p.g.spawns,1)

if __name__=="__main__": unittest.main(verbosity=2)
