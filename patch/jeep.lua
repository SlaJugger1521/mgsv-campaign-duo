-- Campaign Duo 0.2.5-test. Host owns the actual sortie vehicle. The guest
-- only manages a named, temporary jeep and a voluntary scripted rear seat.
do
    local channel,name="duo_jeep1","duo_sortie_lv"
    local motion="duoJeepPassenger"
    local run,vehicleFn,vehicleGuard,retiring
    local function log(text) pcall(Dynamite.Log,"duo: jeep "..text) end
    local function notice(text) pcall(TppUiCommand.AnnounceLogView,text) end
    local function cmd(id,op) return GameObject.SendCommand(id,{id=op}) end
    local function real(id)
        return type(id)=="number" and id~=GameObject.NULL_ID and Tpp.IsVehicle(id)
    end
    local function named() return GameObject.GetGameObjectId("TppVehicle2",name) end
    local function support() return GameObject.GetGameObjectIdByIndex("TppVehicle2",0) end
    local function kind(id)
        local t=cmd(id,"GetVehicleType")
        if t and t==Vehicle.type.EASTERN_LIGHT_VEHICLE then return "E" end
        if t and t==Vehicle.type.WESTERN_LIGHT_VEHICLE then return "W" end
    end
    local function point(x,y,z)
        if type(x)=="number" and type(y)=="number" and type(z)=="number" and
           math.abs(x)<10000 and math.abs(y)<3000 and math.abs(z)<10000 and x*x+y*y+z*z>1 then
            return {x,y,z}
        end
    end
    local function position(id)
        local v,vec,z=cmd(id,"GetPosition")
        if type(v)=="number" then return point(v,vec,z) end
        if v==true then v=vec end
        if not v then return end
        if type(v)=="table" and v[1] then return point(v[1],v[2],v[3]) end
        return point(v:GetX(),v:GetY(),v:GetZ())
    end
    local function localPos() return point(vars.playerPosX,vars.playerPosY,vars.playerPosZ) end
    local function gap(a,b)
        if not a or not b then return math.huge end
        return math.sqrt((a[1]-b[1])^2+(a[2]-b[2])^2+(a[3]-b[3])^2)
    end
    local function empty(id,driver)
        local riders=cmd(id,"GetRiderId")
        if type(riders)~="table" then return false end
        for i,v in pairs(riders) do
            if v~=GameObject.NULL_ID and not (i==1 and driver and v==0) then return false end
        end
        return true
    end
    local function guestStatus(s,what)
        if s.host or not s.serial then return end
        pcall(Dynamite.SetLobbyMemberData,channel,s.tag.."G|"..s.serial.."|"..what)
    end
    local function leave(s,why)
        s.held,s.hint=nil,nil
        if not s.ride then return end
        s.ride=nil
        s.release=true
        if s.fixed then pcall(Player.FixMotionToDefaultOnOkbVehicle,false) s.fixed=nil end
        if why~="motion ended" and why~="other animation" then pcall(Player.RequestToStopDirectMotion) end
        log("exit "..why)
        guestStatus(s,"off")
    end
    local function owns(s,id)
        return s and s.attempt and s.mission==mvars and real(id) and
            (not s.id or s.id==id) and named()==id and kind(id)==s.model
    end
    function e.DuoJeepBlocksSave(carry)
        local s=retiring or run
        if not s or not s.attempt or s.mission~=mvars then return false end
        return owns(s,support()) or (carry and owns(s,vars.playerVehicleGameObjectId))
    end
    local function despawn(s)
        if s.host or not s.attempt or s.mission~=mvars then return end
        retiring=s
        local id=named()
        if not real(id) or not cmd(id,"IsAlive") then
            if s.id or Dynamite.GetRealTime()-s.attempt>8 then retiring=nil s.attempt=nil end
            return
        end
        if not owns(s,id) then retiring=nil s.attempt=nil return end
        s.id=id
        if vars.playerVehicleGameObjectId==id or not empty(id,false) then return end
        GameObject.SendCommand(id,{id="Despawn"})
        log("remove guest jeep")
    end
    function e.DuoJeepReset()
        local s=run
        if not s then return end
        run=nil
        pcall(leave,s,"reset")
        pcall(despawn,s)
        pcall(Dynamite.SetLobbyMemberData,channel,"")
    end
    -- Do not count the temporary visual copy as a second recoverable vehicle.
    -- Leave ordinary mission vehicles and the guest's own relief slot alone.
    local function guard()
        if vehicleGuard then return TppTerminal.OnFultonVehicle==vehicleGuard end
        if type(TppTerminal.OnFultonVehicle)~="function" then return false end
        vehicleFn=TppTerminal.OnFultonVehicle
        vehicleGuard=function(id,...)
            local ok,ours=pcall(owns,retiring or run,id)
            if ok and ours then
                log("ignored duplicate vehicle recovery")
                return
            end
            return vehicleFn(id,...)
        end
        TppTerminal.OnFultonVehicle=vehicleGuard
        return TppTerminal.OnFultonVehicle==vehicleGuard
    end
    local function active()
        if not vars or not mvars or not svars or not TppMain.IsCoop(vars.missionCode) then return end
        local pick=e.duoDeployment
        if type(pick)~="string" or #pick>112 or e.DynamiteParseSelect(pick)~=vars.missionCode then return end
        if mvars.duoClosing or mvars.mis_isReserveMissionClear or mvars.mis_isReserveGameOver or
           mvars.mis_isAborting or svars.mis_isDefiniteMissionClear or svars.mis_isDefiniteGameOver or
           not TppGameStatus.IsSet("Mission","S_IS_ONLINE") or not Dynamite.HasLobbyPartner() or
           Dynamite.GetMemberCount()~=2 or not PlayerInfo or not Vehicle or not Vehicle.type then return end
        if PlayerInfo.GetLocalPlayerIndex()~=(Dynamite.IsHost() and 0 or 1) then return end
        return pick
    end
    local function playable()
        if mvars.mis_missionStateIsNotInGame or mvars.dyn_heliLocalBoarded or mvars.dyn_exfilWaitFn or
           mvars.dyn_exfilSent or mvars.mis_isOutsideOfMissionArea or DemoDaemon.IsDemoPlaying() or
           DemoDaemon.IsDemoPaused() or TppDemo.IsNotPlayable() or not e.CheckMissionState(false,false,false,false) or
           not Tpp.IsPlayerStatusNormal() or TppGameStatus.IsSet("TppMain.lua","S_IS_BLACK_LOADING") then return end
        local req=mvars.demo_playRequestInfo
        if req and ((req.demoBlock and next(req.demoBlock)) or (req.missionBlock and next(req.missionBlock))) then return end
        local phase=TppSequence.GetCurrentSequenceName()
        return type(phase)=="string" and phase:match("^Seq_Game_") and phase~="Seq_Game_SkullFaceToPlant"
            and phase~="Seq_Game_Opening" and not phase:find("Tutorial") and e.DynamiteLocalHeliState()==0
    end
    local function report(s,now,state,p,yaw)
        s.seq=s.seq+1
        local msg=string.format("%sH|%s|%d|%s|%s|%.0f|%.0f|%.0f|%.0f",s.tag,s.serial,s.seq,
            s.model,state,p[1]*100,p[2]*100,p[3]*100,(yaw%360)*10)
        Dynamite.SetLobbyMemberData(channel,msg)
        s.lastSent,s.lastState,s.lastPos=now,state,p
    end
    local function host(s,now)
        if now<s.nextPoll or s.done then return end
        s.nextPoll=now+.10
        local id=support()
        if not real(id) or not cmd(id,"IsAlive") or not kind(id) or
           (s.id and (id~=s.id or s.model~=kind(id))) then
            if s.id then
                report(s,now,"X",s.lastPos,s.yaw)
                s.done=true
                log("host vehicle gone")
            elseif now-s.start>25 then s.done=true log("no sortie jeep") end
            return
        end
        local p=position(id)
        if not p then
            if not s.badPos then log("host position unavailable") s.badPos=true end
            return
        end
        if not s.id then
            s.id,s.model,s.serial=id,kind(id),string.format("%.0f",now*1000)
            log("host sortie "..s.model)
        end
        local driving=vars.playerVehicleGameObjectId==id
        local state=driving and (empty(id,true) and "D" or "B") or "P"
        local delta=gap(p,s.lastPos)
        local moving=delta>.12
        if driving and type(vars.playerRotY)=="number" and math.abs(vars.playerRotY)<100000 then s.yaw=vars.playerRotY end
        s.yaw=s.yaw or 0
        if state~=s.lastState then log("driver "..state) end
        if not s.lastSent or s.lastState~=state or now-s.lastSent>=(moving and .19 or .85) then
            report(s,now,state,p,s.yaw)
        end
        local reply=Dynamite.GetPartnerMemberData(channel)
        local prefix=s.tag.."G|"..s.serial.."|"
        if type(reply)=="string" and reply:sub(1,#prefix)==prefix then
            local status=reply:sub(#prefix+1)
            if status~=s.response and (status=="ready" or status=="on" or status=="off" or status=="failed") then
                log("guest "..status)
                if status=="on" then notice("Duo: passenger on board") end
                if status=="failed" then notice("Duo: guest jeep unavailable") end
                s.response=status
            end
        end
    end
    local function receive(s,now)
        if now<s.nextPoll then return end
        s.nextPoll=now+.07
        local msg=Dynamite.GetPartnerMemberData(channel)
        if type(msg)~="string" or #msg>216 or msg:sub(1,#s.tag)~=s.tag then return end
        local token,n,car,state,x,y,z,yaw=msg:sub(#s.tag+1):match("^H|(%d+)|(%d+)|([EW])|([PDBX])|(%-?%d+)|(%-?%d+)|(%-?%d+)|(%d+)$")
        if not token or #token>19 or #n>7 or #x>8 or #y>8 or #z>8 or #yaw>4 then return end
        n,yaw=tonumber(n),tonumber(yaw)/10
        if n<1 or yaw>360 or (s.serial and (s.serial~=token or s.model~=car or n<=s.seq)) then return end
        local p=point(tonumber(x)/100,tonumber(y)/100,tonumber(z)/100)
        if not p then return end
        if state=="X" then
            if s.serial then leave(s,"vehicle gone") despawn(s) s.done=true end
            return
        end
        local dist=gap(p,s.target)
        local dt=now-(s.received or now)
        if not s.serial or s.resync or dt>3 or dist>6+math.min(dt,3)*55 then
            if s.serial then leave(s,"resync") end
            local c=s.resync
            if not c or c.token~=token or c.car~=car or now-c.at>2.5 or gap(c.p,p)>6+(now-c.at)*55 then
                s.resync={at=now,p=p,token=token,car=car,n=n}
                return
            end
            if n<=c.n or now-c.at<.08 then return end
            if s.serial and (gap(localPos(),p)>100 or gap(c.p,p)>1) then
                s.resync={at=now,p=p,token=token,car=car,n=n}
                return
            end
            s.resync,s.target,s.hits=nil,nil,1
            dt=0
        end
        if not s.target or dist>.35 or s.state~=state or dt>2.5 then s.still=now end
        if not s.serial then log("received sortie "..car) end
        s.serial,s.seq,s.model,s.state,s.received=token,n,car,state,now
        s.hits=(s.hits or 0)+1
        s.prev,s.target,s.yaw,s.dt=s.target,p,yaw,dt
        if state~="D" then leave(s,"driver left or seat occupied") end
    end
    local function failed(s,why)
        log("unavailable "..why)
        leave(s,why)
        guestStatus(s,"failed")
        s.done=true
        if s.attempt then pcall(despawn,s) end
    end
    local function provision(s,now)
        if s.id then return true end
        if not s.attempt then
            -- Only materialize next to a player on the same local map. Never
            -- use a peer-supplied name, index, script path or arbitrary model.
            if s.hits<2 or gap(localPos(),s.target)>125 or vars.playerVehicleGameObjectId~=GameObject.NULL_ID then return end
            local own=support()
            if real(own) and cmd(own,"IsAlive") then failed(s,"guest has vehicle") return end
            if real(named()) or not guard() then failed(s,"name or terminal busy") return end
            local t=({E=Vehicle.type.EASTERN_LIGHT_VEHICLE,W=Vehicle.type.WESTERN_LIGHT_VEHICLE})[s.model]
            if not t then failed(s,"type missing") return end
            local p=s.target
            s.attempt,s.spawnAt=now,p
            log("spawn request "..s.model)
            GameObject.SendCommand({type="TppVehicle2"},{id="Spawn",name=name,type=t,
                position=Vector3(p[1],p[2],p[3]),rotY=s.yaw})
        end
        local id=named()
        if real(id) and cmd(id,"IsAlive") then
            if id==support() or kind(id)~=s.model then
                failed(s,"non-dedicated slot")
                return
            end
            if gap(position(id),s.spawnAt)<12 or gap(position(id),s.target)<12 then
                s.id=id
                log("guest named jeep ready")
                guestStatus(s,"ready")
                return true
            end
        end
        if now-s.attempt>5 then
            failed(s,"spawn not resolved")
        end
    end
    local function follow(s,now)
        if now<(s.nextMove or 0) then return end
        s.nextMove=now+.045
        local p=position(s.id)
        local t=s.target
        if not p or gap(localPos(),t)>200 then return end
        if gap(p,t)>80 and (s.ride or gap(localPos(),t)>100 or now-s.still<1.6) then return end
        local lead=0
        if s.prev and s.dt>=.10 and s.dt<=.65 and gap(s.prev,t)>.15 then
            lead=math.min(now-s.received,.18)/s.dt
        end
        local v={}
        for i=1,3 do v[i]=t[i]+(t[i]-(s.prev or t)[i])*lead end
        local d=gap(p,v)
        local turn=((s.yaw-(s.angle or s.yaw)+180)%360)-180
        if d<.12 and math.abs(turn)<2 and s.angle then return end
        if s.ride and d>14 then leave(s,"vehicle drift") return end
        local gain=d>8 and 1 or .52
        for i=1,3 do v[i]=p[i]+(v[i]-p[i])*gain end
        s.angle=((s.angle or s.yaw)+turn*gain)%360
        GameObject.SendCommand(s.id,{id="SetPosition",position=Vector3(v[1],v[2],v[3]),rotY=s.angle})
    end
    local function toggle(s,now)
        if not PlayerVars or not PlayerPad or not PlayerPad.ZOOM_CHANGE then return end
        local pressed=bit.band(PlayerVars.scannedButtonsDirect,PlayerPad.ZOOM_CHANGE)~=0
        if not pressed then s.release,s.held=nil,nil return end
        for _,button in pairs({PlayerPad.UP,PlayerPad.DOWN,PlayerPad.LEFT,PlayerPad.RIGHT,PlayerPad.ACTION}) do
            if bit.band(PlayerVars.scannedButtonsDirect,button)~=0 then s.release=true s.held=nil return end
        end
        if s.release then return end
        s.held=s.held or now
        if now-s.held>=.55 then s.release=true s.held=nil return true end
    end
    local function board(s,now)
        if s.ride then
            if toggle(s,now) then leave(s,"manual") return end
            if s.ride=="start" and now-s.boardAt>5 then leave(s,"motion timeout") return end
            if gap(localPos(),s.target)>10 then
                s.far=s.far or now
                if now-s.far>1.5 then leave(s,"passenger drift") end
            else s.far=nil end
            return
        end
        if s.state~="D" or now-s.still<.65 or now-s.received>1.6 or
           gap(localPos(),position(s.id))>3.7 or gap(localPos(),s.target)>4 or
           TppUiCommand.IsMbDvcTerminalOpened() or TppPlayer.IsDeliveryWarping() or
           PlayerInfo.AndCheckStatus({PlayerStatus.CARRY}) or not PlayerInfo.AndCheckStatus({PlayerStatus.NORMAL_ACTION}) or
           not PlayerInfo.OrCheckStatus({PlayerStatus.STAND,PlayerStatus.SQUAT}) or
           TppGameStatus.IsSet("TppMain.lua","S_DISABLE_PLAYER_PAD") or
           TppGameStatus.IsSet("TppDemo.lua","S_DISABLE_PLAYER_PAD") then
            s.held=nil
            s.hint=nil
            return
        end
        if not s.hint then
            if not s.hintAt or now-s.hintAt>6 then notice("Duo: hold V for rear seat") s.hintAt=now end
            log("passenger available")
            s.hint=true
        end
        if not toggle(s,now) then return end
        if not Player.RequestToPlayDirectMotion or not Player.RequestToStopDirectMotion then failed(s,"no passenger motion") return end
        s.ride,s.boardAt,s.far="start",now,nil
        log("boarding")
        Player.RequestToPlayDirectMotion{motion,
            {"/Assets/tpp/motion/SI_game/fani/bodies/snap/snapplv/snapplv_s_rde_rear_st_l.gani",
             false,name,"CNP_ppos_c","MTP_GLOBAL_C",true},
            {"stateDirectPlayRideRearLeftSeatOnVehicle",true,name,"CNP_ppos_c","MTP_GLOBAL_C",true}}
    end
    function e.DuoJeepMessage(message,key,stage,finished)
        local s=run
        if not s or not s.ride or message~=Fox.StrCode32("DirectMotion") then return end
        if key~=Fox.StrCode32(motion) then
            if stage==Fox.StrCode32("Start") then leave(s,"other animation") end
            return
        end
        if stage==Fox.StrCode32("End") or finished==1 then leave(s,"motion ended")
        elseif stage==Fox.StrCode32("PlayEnd") and s.ride=="start" then
            s.ride="on"
            if Player.FixMotionToDefaultOnOkbVehicle then s.fixed=pcall(Player.FixMotionToDefaultOnOkbVehicle,true) end
            log("passenger attached")
            guestStatus(s,"on")
            notice("Duo: hold V to leave")
        end
    end
    local function tick()
        if retiring then
            if retiring.mission~=mvars then retiring=nil
            else
                local now=Dynamite.GetRealTime()
                if now>=(retiring.nextClean or 0) then
                    retiring.nextClean=now+1
                    despawn(retiring)
                end
                if retiring then return end
            end
        end
        local pick=active()
        if run and (not pick or run.pick~=pick or run.host~=Dynamite.IsHost()) then e.DuoJeepReset() end
        if not pick then return end
        if run and run.done then return end
        if not playable() then
            if run then
                leave(run,"gameplay suspended")
                if not run.host then run.still=Dynamite.GetRealTime() end
            end
            return
        end
        local now=Dynamite.GetRealTime()
        if not run then
            if not GameObject.DoesGameObjectExistWithTypeName("TppVehicle2") then return end
            run={host=Dynamite.IsHost(),pick=pick,tag=pick.."|",seq=0,nextPoll=0,start=now,mission=mvars}
            log(run.host and "watch host" or "watch guest")
        end
        local s=run
        if s.host then host(s,now) return end
        receive(s,now)
        if s.done or s.resync or not s.target then return end
        if now-s.received>3 then
            leave(s,"stale driver")
            if now-s.received>15 and s.attempt then failed(s,"lost host") end
            return
        end
        if not provision(s,now) then return end
        if named()~=s.id or support()==s.id or not cmd(s.id,"IsAlive") or kind(s.id)~=s.model then failed(s,"local vehicle gone") return end
        if vars.playerVehicleGameObjectId~=GameObject.NULL_ID or not empty(s.id,false) then
            leave(s,"local seat busy")
            return
        end
        follow(s,now)
        board(s,now)
    end
    function e.DuoJeepTick()
        local ok,err=pcall(tick)
        if not ok then
            if run then pcall(leave,run,"script error") run.done=true pcall(despawn,run) end
            if not mvars.duoJeepError then mvars.duoJeepError=true log("fallback "..tostring(err)) end
        end
    end
end
