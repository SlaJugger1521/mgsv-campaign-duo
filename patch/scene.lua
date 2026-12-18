-- Campaign Duo 0.2.2-test. Native cinematics only, never dispatch a scene from a packet.
do
    local channel,owner,flag = "duo_scene2","CampaignDuoScene","S_INVISIBLE_UNRELATED_DEMO"
    local scene,hidden,original,wrapper,serial = nil,false,nil,nil,0
    local ignored,actualPick,actualCode
    local demoPlay,demoEnd,demoSkip,demoInterrupt,demoDisable = Fox.StrCode32("Play"),Fox.StrCode32("Finish"),Fox.StrCode32("Skip"),Fox.StrCode32("Interrupt"),Fox.StrCode32("Disable")
    local function log(text) pcall(Dynamite.Log,"duo: scene "..text) end
    local function visuals(on)
        if on == hidden then return end
        if on then
            local ok = pcall(TppGameStatus.Set,owner,flag)
            hidden=ok
            if not ok then log("visibility unavailable") end
        else
            local ok = pcall(TppGameStatus.Reset,owner,flag)
            if ok then hidden=false else log("visibility reset pending") end
        end
    end
    local function discard(reason)
        visuals(false)
        if scene then
            scene=nil
            pcall(Dynamite.SetLobbyMemberData,channel,"")
            if reason then log(reason) end
        end
    end
    function e.DuoSceneReset()
        discard(nil)
        if wrapper and TppDemo.CanStartPlay==wrapper then TppDemo.CanStartPlay=original end
        wrapper,original,ignored,actualPick,actualCode=nil,nil,nil,nil,nil
    end
    local function active()
        if not mvars or not svars or not vars or not TppMain.IsCoop(vars.missionCode) then return end
        if mvars.duoClosing or mvars.mis_isAborting or mvars.mis_isReserveGameOver or mvars.mis_isReserveMissionClear or
           svars.mis_isDefiniteGameOver or svars.mis_isDefiniteMissionClear or mvars.dyn_exfilWaitFn or
           mvars.dyn_exfilSent or (mvars.dyn_exfilPartnerKind or 0)~=0 then return end
        local pick=e.duoDeployment
        if type(pick)~="string" or #pick>112 then return end
        if pick~=actualPick then actualPick,actualCode=pick,e.DynamiteParseSelect(pick) end
        if actualCode~=vars.missionCode then return end
        if not TppGameStatus.IsSet("Mission","S_IS_ONLINE") or not Dynamite.HasLobbyPartner() or Dynamite.GetMemberCount()~=2 then return end
        return pick
    end
    local function idForName(name)
        if not name or not mvars.dem_demoList or not mvars.dem_demoFlags then return end
        local id=mvars.dem_demoList[name]
        local flags=mvars.dem_demoFlags[name]
        if type(id)~="string" or not id:match("^[%w_%-]+$") or #id>80 or not flags or flags.isInGame then return end
        if name=="_openingDemo" or not mvars.dem_invDemoList or mvars.dem_invDemoList[id]~=name then return end
        return id
    end
    local function registered(id)
        if mvars.dem_invDemoList then return idForName(mvars.dem_invDemoList[id]) end
    end
    local function start(id,pick,now)
        discard(nil)
        local counts=mvars.duoSceneCounts or {}
        mvars.duoSceneCounts=counts
        counts[id]=(counts[id] or 0)+1
        serial=serial+1
        local token=string.format("%.0f",now*1000).."-"..tostring(serial)
        scene={id=id,pick=pick,tag=pick.."|"..id.."|"..counts[id].."|",token=token,
            host=Dynamite.IsHost(),born=now,phase="Q",stage="-",nextSend=0,nextPoll=0,
            pulse=0,lastPulse=0,peer="-",ack=0,readyPulse=0,history={}}
        log("prepare "..id)
        return scene
    end
    local function setPhase(s,phase,stage)
        stage=stage or "-"
        if s.phase~=phase or s.stage~=stage then
            s.phase,s.stage,s.nextSend,s.readyPulse=phase,stage,0,0
            s.history={}
            s.readySince=nil
        end
    end
    local function read(s,now)
        if now<s.nextPoll then return end
        s.nextPoll=now+.10
        local msg=Dynamite.GetPartnerMemberData(channel)
        if type(msg)~="string" or #msg>380 or msg:sub(1,#s.tag)~=s.tag then
            s.fresh=nil
            return
        end
        local who,token,echo,phase,stage,beat,ack=msg:sub(#s.tag+1):match("^([HG])|(%d+%-%d+)|([%d%-]+)|([QPWRD])|([%w_%-]+)|(%d+)|(%d+)$")
        if not who or who==(s.host and "H" or "G") or #token>32 or #stage>72 or #beat>7 or #ack>7 then return end
        if echo~="-" and echo~=s.token then return end
        if s.peer~="-" and token~=s.peer then return end
        beat,ack=tonumber(beat),tonumber(ack)
        if beat<=s.lastPulse or ack>s.pulse then return end
        if s.peer=="-" then s.nextSend=0 end
        s.peer,s.lastPulse,s.otherPhase,s.otherStage,s.ack=token,beat,phase,stage,ack
        if echo==s.token then s.fresh=now else s.fresh=nil end
    end
    local function write(s,now)
        if now<s.nextSend then return end
        s.pulse=s.pulse+1
        local msg=s.tag..(s.host and "H" or "G").."|"..s.token.."|"..s.peer.."|"..s.phase.."|"..s.stage.."|"..s.pulse.."|"..s.lastPulse
        if Dynamite.SetLobbyMemberData(channel,msg)~=false then
            if s.phase=="R" and s.readyPulse==0 then s.readyPulse=s.pulse end
            s.nextSend=now+(s.phase=="P" and 1.8 or s.phase=="Q" and .35 or .55)
        else s.nextSend=now+.3 end
    end
    -- Wait only once, after all checks owned by MGSV have passed. Always fall back to local playback.
    local function readyToPlay(id)
        if not registered(id) then return true end
        local pick=active()
        if not pick then return true end
        if DemoDaemon.IsDemoPlaying() or DemoDaemon.IsDemoPaused() then return true end
        local now=Dynamite.GetRealTime()
        if scene and (scene.phase=="P" or scene.pick~=pick) then return true end
        local s=scene
        if not s or s.phase~="Q" then s=start(id,pick,now) end
        if s.id~=id or s.pass then return true end
        s.frames=(s.frames or 0)+1
        read(s,now)
        write(s,now)
        if s.fresh or now-s.born>=2.4 or s.frames>=240 then
            s.pass=true
            log((s.fresh and "paired " or "local timeout ")..id)
            return true
        end
        return false
    end
    local function hook()
        if wrapper or type(TppDemo.CanStartPlay)~="function" then return end
        local native=TppDemo.CanStartPlay
        local function gate(id,...)
            local ok=native(id,...)
            if not ok then return ok end
            local safe,can=pcall(readyToPlay,id)
            if not safe then discard("start check unavailable") return ok end
            return can
        end
        original,wrapper=native,gate
        TppDemo.CanStartPlay=gate
        log("watching "..vars.missionCode)
    end
    local function playing(id,pick,now)
        local s=scene
        if not s or s.pick~=pick or s.id~=id or (s.phase~="Q" and s.phase~="P") then s=start(id,pick,now) end
        if s.phase=="P" then return end
        setPhase(s,"P")
        s.started=now
        visuals(true)
        read(s,now)
        write(s,now)
        log("play "..id)
    end
    local function ended(s,now)
        visuals(false)
        if s.phase~="P" then return end
        setPhase(s,"W")
        s.ended=now
        write(s,now)
        log("finish "..s.id)
    end
    local function event(message,code)
        if not mvars or not mvars.dem_invScdDemolist then return end
        local name=mvars.dem_invScdDemolist[code]
        if not name then return end
        if message==demoPlay then
            local pick=active()
            local id=pick and idForName(name)
            if id then ignored=nil playing(id,pick,Dynamite.GetRealTime()) end
        elseif scene and mvars.dem_demoList and mvars.dem_demoList[name]==scene.id then
            if message==demoInterrupt or (message==demoDisable and scene.phase=="P") then
                ignored=scene.id
                discard("interrupted")
            elseif message==demoEnd or message==demoSkip then
                ignored=scene.id
                ended(scene,Dynamite.GetRealTime())
            end
        end
    end
    function e.DuoSceneEvent(message,code)
        local ok=pcall(event,message,code)
        if not ok then discard("event unavailable") end
    end
    local restricted={
        Seq_Game_KillQuiet=true,Seq_Game_QuietDead=true,Seq_Game_ShootSahelan=true,
        Seq_Game_TalkSkullFace=true,Seq_Game_SkullFaceToPlant=true,Seq_Game_KillSkullFace=true,
        Seq_Game_LoadSnakeForDD=true,Seq_Game_LiquidFight=true,Seq_Game_Opening=true,
        Seq_Game_MissionSetting=true,Seq_Game_DebugPlayMovie=true,Seq_Game_CallHeli=true,
    }
    local function free(s)
        if mvars.mis_missionStateIsNotInGame or mvars.mis_isOutsideOfMissionArea or
           mvars.dem_enableWaitBlockLoadOnDemoSkip or mvars.dem_tempPlayerInfo or mvars.dem_waitingMoveToPosition or
           mvars.dem_gameCameraInterpWaitingDemoName or mvars.dyn_heliLocalBoarded then return end
        if mvars.demo_finishWaitRequestInfo and next(mvars.demo_finishWaitRequestInfo) then return end
        local req=mvars.demo_playRequestInfo
        if req and ((req.demoBlock and next(req.demoBlock)) or (req.missionBlock and next(req.missionBlock))) then return end
        if mvars.seq_demoSequneceList and mvars.seq_demoSequneceList[svars.seq_sequence] then return end
        local phase=TppSequence.GetCurrentSequenceName()
        if type(phase)~="string" or not phase:match("^Seq_Game[%w_]+$") or #phase>72 or
           phase:find("Tutorial") or restricted[phase] then return end
        if not e.CheckMissionState(false,false,false,false) or not Tpp.IsPlayerStatusNormal() or TppPlayer.IsDeliveryWarping() then return end
        if TppGameStatus.IsSet("TppMain.lua","S_IS_BLACK_LOADING") or TppGameStatus.IsSet("TppMain.lua","S_DISABLE_PLAYER_PAD")
           or TppGameStatus.IsSet("TppDemo.lua","S_DISABLE_PLAYER_PAD") then return end
        if TppUiCommand.IsMbDvcTerminalOpened and TppUiCommand.IsMbDvcTerminalOpened() then return end
        if Player and Player.IsVarsCurrentItemCBox and Player.IsVarsCurrentItemCBox() then return end
        if PlayerInfo.GetLocalPlayerIndex()~=(s.host and 0 or 1) or vars.playerVehicleGameObjectId~=GameObject.NULL_ID or
           e.DynamiteLocalHeliState()~=0 then return end
        if not PlayerInfo.AndCheckStatus({PlayerStatus.NORMAL_ACTION}) or
           not PlayerInfo.OrCheckStatus({PlayerStatus.STAND,PlayerStatus.SQUAT}) or
           PlayerInfo.AndCheckStatus({PlayerStatus.CARRY}) then return end
        return phase
    end
    local function pos(i)
        local v=Dynamite.GetPlayerPosition(i)
        local x,y,z=v:GetX(),v:GetY(),v:GetZ()
        if not (math.abs(x)<10000 and math.abs(y)<3000 and math.abs(z)<10000) or x*x+y*y+z*z<1 then return end
        return {x,y,z}
    end
    local function d2(a,b)
        return (a[1]-b[1])^2+(a[2]-b[2])^2+(a[3]-b[3])^2
    end
    local function complete(s,now,why)
        setPhase(s,"D")
        s.done=now
        log(why.." "..s.id)
        write(s,now)
    end
    local function bringBack(s,now)
        if s.host or s.phase~="R" or s.otherPhase~="R" or s.otherStage~=s.stage or
           not s.fresh or now-s.fresh>1.5 or s.readyPulse==0 or s.ack<s.readyPulse then
            s.readySince=nil
            s.history={}
            return
        end
        if not s.readySince then s.readySince=now end
        if now<(s.nextSample or 0) then return end
        s.nextSample=now+.23
        local h,g=pos(0),pos(1)
        if not h or not g then return end
        local dist=d2(h,g)
        if dist<=12.25 then complete(s,now,"already near") return end
        if dist>250*250 or math.abs(h[2]-g[2])>28 then return end
        local trail=s.history
        local last=trail[#trail]
        if last and d2(last,h)>16 then s.readySince=nil s.history={} return end
        trail[#trail+1]=h
        if #trail>14 then table.remove(trail,1) end
        if now-s.readySince<.65 or #trail<3 then return end
        -- Only use a point seen on the local copy of the host, never coordinates sent in a packet.
        local target
        for i=#trail-1,1,-1 do
            local p=trail[i]
            local gap=d2(p,h)
            if gap>=2.25 and gap<=9 and math.abs(p[2]-h[2])<.7 then target=p break end
        end
        if not target and now-s.readySince<2.1 then return end
        if active()~=s.pick or Dynamite.IsHost() or free(s)~=s.stage or DemoDaemon.IsDemoPlaying() or DemoDaemon.IsDemoPaused() then return end
        setPhase(s,"D")
        s.done=now
        local why
        if target then
            TppPlayer.Warp{pos=target,rotY=vars.playerRotY or 0,fobRespawn=true}
            why="guest to trail"
        else
            Dynamite.WarpToPartner()
            why="guest to host"
        end
        complete(s,now,why)
    end
    local function tick()
        if hidden and (not scene or scene.phase~="P") then visuals(false) end
        local pick=active()
        if not pick then
            if scene or wrapper then e.DuoSceneReset() end
            return
        end
        hook()
        local now=Dynamite.GetRealTime()
        if scene and (scene.pick~=pick or scene.host~=Dynamite.IsHost()) then discard("new deployment") end
        local watching=DemoDaemon.IsDemoPlaying() or DemoDaemon.IsDemoPaused()
        if not watching then ignored=nil end
        if watching and TppDemo.IsNotPlayable() then
            if not scene or scene.phase~="P" then
                local list=DemoDaemon.GetPlayingDemoId()
                if type(list)=="table" then
                    for _,id in ipairs(list) do
                        if id~=ignored and registered(id) then playing(id,pick,now) break end
                    end
                end
            end
        end
        local s=scene
        if not s then return end
        if s.phase=="Q" and now-s.born>12 then discard("request expired") return end
        if s.phase=="P" then
            if now-s.started>900 then discard("scene timeout") return end
            if not watching then
                s.gap=s.gap or now
                if now-s.gap>.65 then ended(s,now) end
            else s.gap=nil end
        elseif s.phase=="D" then
            if now-s.done>3 then discard(nil) return end
        elseif s.ended then
            if now-s.ended>32 then discard("no safe reunion") return end
            local stage
            if not watching and not TppDemo.IsNotPlayable() then stage=free(s) end
            if stage then
                if s.candidate~=stage then s.candidate,s.since=stage,now end
                if now-s.since>=1.15 then setPhase(s,"R",stage)
                else setPhase(s,"W") end
            else s.candidate=nil setPhase(s,"W") end
        end
        read(s,now)
        if s.host and s.otherPhase=="D" and s.fresh and s.ended and s.phase~="D" then complete(s,now,"partner ready") end
        write(s,now)
        if not watching and s.phase=="R" then bringBack(s,now) end
    end
    function e.DuoSceneTick()
        local ok,err=pcall(tick)
        if not ok then
            discard(nil)
            if not mvars.duoSceneError then mvars.duoSceneError=true log("fallback "..tostring(err)) end
        end
    end
end
