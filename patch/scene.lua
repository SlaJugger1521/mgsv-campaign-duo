-- Campaign Duo 0.2.3-test. Use local mission assets and the native demo queue.
do
    local channel,owner,flag = "duo_scene3","CampaignDuoScene","S_INVISIBLE_UNRELATED_DEMO"
    local scene,hidden,original,wrapper,serial = nil,false,nil,nil,0
    local ignored,actualPick,actualCode
    local nextOffer,blocked = 0,nil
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
    local function queued()
        local req=mvars.demo_playRequestInfo
        return req and ((req.demoBlock and next(req.demoBlock)) or (req.missionBlock and next(req.missionBlock)))
    end
    local function cancelPending(s)
        -- Only this exact, still unconsumed spectator request belongs to us.
        local a=s.request
        if not a or not mvars or not mvars.demo_playRequestInfo or
           mvars.demo_playRequestInfo[a.key]~=a.queue or a.queue[s.id]~=a.entry or
           mvars.dem_demoFuncs[a.name]~=a.funcs or mvars.dem_demoFlags[a.name]~=a.flags or
           (mvars.dem_playedList and mvars.dem_playedList[a.name]) then return end
        a.queue[s.id]=nil
        mvars.dem_demoFlags[a.name],mvars.dem_demoFuncs[a.name]=a.oldFlags,a.oldFuncs
        if not queued() and not DemoDaemon.IsDemoPlaying() and not DemoDaemon.IsDemoPaused() and
           not (mvars.demo_finishWaitRequestInfo and next(mvars.demo_finishWaitRequestInfo)) then
            TppDemo.EnableGameStatus("all")
        end
        log("cancel spectator "..s.id)
    end
    local function restoreBlock(s)
        if not s.restore or not mvars or mvars~=s.restore.mission or e.duoDeployment~=s.pick or
           mvars.mis_isAborting or mvars.duoClosing or mvars.mis_isReserveMissionClear or
           mvars.mis_isReserveGameOver or svars.mis_isDefiniteMissionClear or svars.mis_isDefiniteGameOver or
           TppSequence.GetCurrentSequenceName()~=s.restore.stage or queued() or DemoDaemon.IsDemoPlaying() or
           DemoDaemon.IsDemoPaused() or (mvars.demo_finishWaitRequestInfo and next(mvars.demo_finishWaitRequestInfo)) then return end
        if TppScriptBlock.GetCurrentPackListName("demo_block")==s.restore.loaded then
            TppScriptBlock.LoadDemoBlock(s.restore.old)
            log("restored demo block "..s.id)
        end
        s.restore=nil
    end
    local function discard(reason)
        visuals(false)
        if scene then
            if scene.offer then blocked=scene.offer end
            if scene.request then pcall(cancelPending,scene) end
            scene=nil
            pcall(Dynamite.SetLobbyMemberData,channel,"")
            if reason then log(reason) end
        end
    end
    function e.DuoSceneReset()
        discard(nil)
        if wrapper and TppDemo.CanStartPlay==wrapper then TppDemo.CanStartPlay=original end
        wrapper,original,ignored,actualPick,actualCode=nil,nil,nil,nil,nil
        nextOffer,blocked=0,nil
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
    local function idForName(name,allowUnplayed)
        if type(name)~="string" or not mvars.dem_demoList or not mvars.dem_demoFlags then return end
        local id=mvars.dem_demoList[name]
        local flags=mvars.dem_demoFlags[name]
        if type(id)~="string" or not id:match("^[%w_%-]+$") or #id>80 or (not flags and not allowUnplayed) then return end
        if flags and (flags.isInGame or flags.isExecMissionClear or flags.isExecGameOver) then return end
        if name=="_openingDemo" or not mvars.dem_invDemoList or mvars.dem_invDemoList[id]~=name then return end
        return id
    end
    local function registered(id)
        if mvars.dem_invDemoList then return idForName(mvars.dem_invDemoList[id]) end
    end
    local function modeFor(id)
        local name=mvars.dem_invDemoList[id]
        local f=mvars.dem_demoFlags[name]
        if not f or not id:match("^p%d%d_%d+") or name:sub(1,1)=="_" then return "-" end
        if vars.missionCode==10040 and id=="p31_020010" and svars.isDemoArea2 and not svars.isDemoArea then return "F" end
        return f.useDemoBlock and "B" or "M"
    end
    local function start(id,pick,now,offer)
        discard(nil)
        local counts=mvars.duoSceneCounts or {}
        mvars.duoSceneCounts=counts
        local round=offer and offer.round or (counts[id] or 0)+1
        if not offer then counts[id]=round end
        serial=serial+1
        local token=string.format("%.0f",now*1000).."-"..tostring(serial)
        scene={id=id,pick=pick,tag=pick.."|"..id.."|"..round.."|",token=token,
            host=Dynamite.IsHost(),born=now,phase=offer and "A" or "Q",stage="-",nextSend=0,nextPoll=0,
            mode=offer and offer.mode or modeFor(id),offer=offer and offer.token,round=round,
            pulse=0,lastPulse=0,peer="-",ack=0,readyPulse=0,history={}}
        if offer then scene.peer=offer.token end
        log((offer and "host offer " or "prepare ")..id)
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
        local who,token,echo,phase,stage,beat,ack=msg:sub(#s.tag+1):match("^([HG])|(%d+%-%d+)|([%d%-]+)|([AQPWRD])|([%w_%-]+)|(%d+)|(%d+)$")
        if not who or who==(s.host and "H" or "G") or #token>32 or #stage>72 or #beat>7 or #ack>7 then return end
        if echo~="-" and echo~=s.token then return end
        if s.peer~="-" and token~=s.peer then return end
        beat,ack=tonumber(beat),tonumber(ack)
        if beat<=s.lastPulse or ack>s.pulse then return end
        if s.peer=="-" or phase~=s.otherPhase then s.nextSend=0 end
        s.peer,s.lastPulse,s.otherPhase,s.otherStage,s.ack=token,beat,phase,stage,ack
        if echo==s.token then s.fresh=now else s.fresh=nil end
        if s.host and s.fresh and phase=="A" and not s.invited then
            s.invited=true
            log("guest preparing "..s.id)
        end
    end
    local function write(s,now)
        if now<s.nextSend then return end
        s.pulse=s.pulse+1
        local stage=s.stage
        if s.host and (s.phase=="Q" or s.phase=="P") then stage=s.mode end
        local msg=s.tag..(s.host and "H" or "G").."|"..s.token.."|"..s.peer.."|"..s.phase.."|"..stage.."|"..s.pulse.."|"..s.lastPulse
        if Dynamite.SetLobbyMemberData(channel,msg)~=false then
            if s.phase=="R" and s.readyPulse==0 then s.readyPulse=s.pulse end
            s.nextSend=now+(s.phase=="P" and s.otherPhase~="A" and 1.8 or (s.phase=="Q" or s.phase=="A") and .35 or .55)
        else s.nextSend=now+.3 end
    end
    local function adopt(s)
        mvars.duoSceneCounts[s.id]=s.round
        setPhase(s,"Q")
        log((s.request and "spectator ready " or "native ready ")..s.id)
    end
    local function validRequest(s,now)
        if active()~=s.pick or Dynamite.IsHost() or PlayerInfo.GetLocalPlayerIndex()~=1 or
           not registered(s.id) or now-s.born>12 then return false end
        s.nextPoll=0
        read(s,now)
        return s.fresh and now-s.fresh<=3 and s.ack>0 and s.otherStage==s.mode and
            (s.otherPhase=="P" or s.otherPhase=="Q")
    end
    local function gateOrigin(s)
        return validRequest(s,Dynamite.GetRealTime())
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
        if s and s.phase=="A" and s.id==id then adopt(s) end
        if not s or s.phase~="Q" then s=start(id,pick,now) end
        if s.id~=id or s.pass then return true end
        s.frames=(s.frames or 0)+1
        read(s,now)
        write(s,now)
        local paired=s.fresh and now-s.fresh<2.5 and (s.otherPhase=="Q" or s.otherPhase=="P")
        local wait=s.host and s.invited and 9 or 2.4
        if paired or now-s.born>=wait or s.frames>=1800 then
            s.pass=true
            log((paired and "paired " or "local timeout ")..id)
            return true
        end
        return false
    end
    local function hook()
        if wrapper or type(TppDemo.CanStartPlay)~="function" then return end
        local native=TppDemo.CanStartPlay
        local function gate(id,checks,...)
            local a=scene and scene.request
            local own=a and scene.id==id and a.entry==checks and a.queue[id]==checks
            if own then
                local ok,valid=pcall(gateOrigin,scene)
                if not ok or not valid then discard("expired spectator "..id) return false end
            end
            local ok=native(id,checks,...)
            if not ok then return ok end
            local safe,can=pcall(readyToPlay,id)
            if not safe then discard("start check unavailable") return not own and ok end
            return can
        end
        original,wrapper=native,gate
        TppDemo.CanStartPlay=gate
        log("watching "..vars.missionCode)
    end
    local function playing(id,pick,now)
        local s=scene
        if s and s.phase=="A" and s.pick==pick and s.id==id then adopt(s) end
        if not s or s.pick~=pick or s.id~=id or (s.phase~="Q" and s.phase~="P") then s=start(id,pick,now) end
        if s.phase=="P" then return end
        if s.request then
            s.spectator=mvars.dem_demoFuncs[s.request.name]==s.request.funcs
            s.request=nil
        end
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
    local function playableStage(phase)
        return type(phase)=="string" and phase:match("^Seq_Game[%w_]+$") and #phase<=72 and
            not phase:find("Tutorial") and not restricted[phase]
    end
    local function free(s,viewing)
        if mvars.mis_missionStateIsNotInGame or mvars.mis_isOutsideOfMissionArea or
           mvars.dem_enableWaitBlockLoadOnDemoSkip or mvars.dem_tempPlayerInfo or mvars.dem_waitingMoveToPosition or
           mvars.dem_gameCameraInterpWaitingDemoName or mvars.dyn_heliLocalBoarded or mvars.dem_reservedDemoId then return end
        if mvars.demo_finishWaitRequestInfo and next(mvars.demo_finishWaitRequestInfo) then return end
        if queued() then return end
        if mvars.seq_demoSequneceList and mvars.seq_demoSequneceList[svars.seq_sequence] then return end
        local phase=TppSequence.GetCurrentSequenceName()
        if not playableStage(phase) then return end
        if not e.CheckMissionState(false,false,false,false) or not Tpp.IsPlayerStatusNormal() or TppPlayer.IsDeliveryWarping() then return end
        if TppGameStatus.IsSet("TppMain.lua","S_IS_BLACK_LOADING") or TppGameStatus.IsSet("TppMain.lua","S_DISABLE_PLAYER_PAD")
           or TppGameStatus.IsSet("TppDemo.lua","S_DISABLE_PLAYER_PAD") then return end
        if TppUiCommand.IsMbDvcTerminalOpened and TppUiCommand.IsMbDvcTerminalOpened() then return end
        if Player and Player.IsVarsCurrentItemCBox and Player.IsVarsCurrentItemCBox() then return end
        if PlayerInfo.GetLocalPlayerIndex()~=(s.host and 0 or 1) or vars.playerVehicleGameObjectId~=GameObject.NULL_ID or
           e.DynamiteLocalHeliState()~=0 then return end
        if not PlayerInfo.AndCheckStatus({PlayerStatus.NORMAL_ACTION}) or
           (not viewing and not PlayerInfo.OrCheckStatus({PlayerStatus.STAND,PlayerStatus.SQUAT})) or
           PlayerInfo.AndCheckStatus({PlayerStatus.CARRY}) then return end
        return phase
    end
    -- A guest can see an invitation without ever entering the host's trigger.
    -- Accept only an unclaimed, current host announcement, and require a live
    -- echo of our new token before touching a local asset or the player.
    local function listen(pick,now)
        if now<nextOffer or Dynamite.IsHost() then return end
        nextOffer=now+.12
        local msg=Dynamite.GetPartnerMemberData(channel)
        local prefix=pick.."|"
        if type(msg)~="string" or #msg>380 or msg:sub(1,#prefix)~=prefix then return end
        local id,n,token,phase,mode,beat=msg:sub(#prefix+1):match("^(p%d%d_%d+[%w_%-]*)|(%d+)|H|(%d+%-%d+)|%-|([QP])|([MBF])|(%d+)|0$")
        if not id or #id>80 or #token>32 or #beat>7 or #n>5 or token==blocked or tonumber(beat)<1 then return end
        if not mvars.dem_invDemoList or (scene and scene.id==id and scene.round==tonumber(n)) then return end
        local name=mvars.dem_invDemoList[id]
        if idForName(name,true)~=id or name:sub(1,1)=="_" then return end
        if mode=="F" and (vars.missionCode~=10040 or id~="p31_020010" or name~="Demo_RescueHostage") then return end
        local last=(mvars.duoSceneCounts or {})[id] or 0
        if tonumber(n)<=last or tonumber(n)>last+16 then return end
        if phase=="P" and tonumber(beat)>32 then return end
        start(id,pick,now,{round=tonumber(n),token=token,mode=mode})
    end
    local function spectator(s,now)
        if s.request or s.entered or now-s.born<.45 or not s.fresh or now-s.fresh>1.8 or s.ack<1 then return end
        if s.otherPhase~="Q" and s.otherPhase~="P" then discard("host cancelled "..s.id) return end
        if s.otherStage~=s.mode or Dynamite.IsHost() or PlayerInfo.GetLocalPlayerIndex()~=1 then return end
        local name=mvars.dem_invDemoList[s.id]
        if idForName(name,true)~=s.id or not mvars.dem_demoFuncs or not mvars.demo_playRequestInfo then return end
        if not free(s,true) or not Player.CanPlayDemo(0) then return end
        -- Give the actual mission entrance priority when the Honey Bee is present.
        -- It owns the two demos, weather, checkpoint and subsequent boss battle.
        if vars.missionCode==10040 then
            if s.id=="p31_020030_000_final" and name=="Demo_SkullFace" and mvars.duoSceneBoss and mvars.duoSceneBoss() then
                s.entered=true
                log("local boss entrance "..s.id)
                return
            end
            if (s.id=="p31_020030_000_final" or s.id=="p31_020035_000_final") and
               GkEventTimerManager.IsTimerActive("Timer_beforeDemo") then return end
        end
        local block=s.mode~="M"
        if not DemoDaemon.FindDemoBody(s.id) then
            if block and not s.loading and mvars.duoSceneBlocks and mvars.duoSceneBlocks[name] then
                s.loading=true
                local old=TppScriptBlock.GetCurrentPackListName("demo_block")
                local alias=vars.missionCode==10040 and
                    ({Demo_RescueHostage="Demo_AttackHostage1",Demo_FondHoneyBee02="Demo_FindHoneyBee1"})[name]
                local list=mvars.duoSceneBlocks
                local selected=name
                if alias and list[alias] and list[alias][1] and list[alias][1]==list[name][1] then selected=alias end
                if old~=selected and old~=name then
                    if old and list[old] then
                        s.restore={mission=mvars,stage=TppSequence.GetCurrentSequenceName(),old=old,loaded=selected}
                    end
                    TppScriptBlock.LoadDemoBlock(selected)
                end
                TppScriptBlock.RequestActivate("demo_block")
                log("loading spectator "..s.id)
            end
            return
        end
        local key=block and "demoBlock" or "missionBlock"
        local queue=mvars.demo_playRequestInfo[key]
        if not queue or queued() or active()~=s.pick or DemoDaemon.IsDemoPlaying() or DemoDaemon.IsDemoPaused() then return end
        if s.mode=="F" then
            TppDemo.SetDemoTransform(name,{identifier="demo_position",locatorName="demoPos_hosFort"})
        end
        local flags={useDemoBlock=block,isSnakeOnly=false,finishFadeOut=false}
        local funcs={}
        local a={key=key,queue=queue,flags=flags,funcs=funcs,name=name,
                 oldFlags=mvars.dem_demoFlags[name],oldFuncs=mvars.dem_demoFuncs[name]}
        -- No objective, reward, or game-state callback is supplied by the peer.
        local ok,accepted=pcall(TppDemo.Play,name,funcs,flags)
        a.entry=queue[s.id]
        if a.entry and mvars.dem_demoFuncs[name]==funcs then s.request=a end
        if not ok or not accepted or not s.request then
            if not s.request and mvars.dem_demoFuncs[name]==funcs then
                mvars.dem_demoFlags[name],mvars.dem_demoFuncs[name]=a.oldFlags,a.oldFuncs
            end
            discard("spectator unavailable "..s.id)
            return
        end
        log("queued spectator "..s.id)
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
    local function complete(s,now,why,how)
        setPhase(s,"D",how)
        s.done=now
        log(why.." "..s.id)
        write(s,now)
    end
    local function bringBack(s,now)
        if s.host or s.phase~="R" or s.otherPhase~="R" or
           (s.otherStage~=s.stage and not (s.spectator and playableStage(s.otherStage))) or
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
        if s.destination then
            if now-s.sent>=.35 and (dist<=16 or d2(s.destination,g)<=4) then
                complete(s,now,"guest arrived","warp")
            end
            return
        end
        if dist<=12.25 then complete(s,now,"already near","near") return end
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
        -- WarpAndWaitBlock resolves the destination terrain even across map
        -- blocks. fobRespawn selects the local player rather than index zero.
        s.destination,s.sent=target or h,now
        log((target and "guest to trail " or "guest to host ")..s.id)
        TppPlayer.Warp{pos=s.destination,rotY=vars.playerRotY or 0,fobRespawn=true}
    end
    local function tick()
        if hidden and (not scene or scene.phase~="P") then visuals(false) end
        if mvars and mvars.duoSceneMask and Dynamite.GetRealTime()>mvars.duoSceneMask then
            if TppSequence.GetCurrentSequenceName()~="Seq_Game_MainGame" then
                mvars.duoSceneMask=nil
            elseif not GkEventTimerManager.IsTimerActive("Timer_beforeDemo") then
                Player.ResetPadMask{settingName="NoMove"}
                mvars.duoSceneMask=nil
                log("released boss controls")
            end
        end
        local pick=active()
        if not pick then
            if scene and scene.restore then pcall(restoreBlock,scene) end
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
        if not watching and (not scene or (scene.ended and not scene.destination) or scene.phase=="D") then
            listen(pick,now)
        end
        local s=scene
        if not s then return end
        read(s,now)
        if s.request and s.request.queue[s.id] and s.request.queue[s.id]~=s.request.entry then s.request=nil end
        if s.request and s.request.queue[s.id]==s.request.entry and not validRequest(s,now) then
            cancelPending(s)
            restoreBlock(s)
            discard("expired spectator "..s.id)
            return
        end
        if (s.phase=="Q" or s.phase=="A") and now-s.born>12 then
            restoreBlock(s)
            discard("request expired "..s.id)
            return
        end
        if s.phase=="A" then
            if not watching then spectator(s,now) end
            if scene~=s then return end
        end
        if s.phase=="P" then
            if now-s.started>900 then discard("scene timeout") return end
            if not watching then
                s.gap=s.gap or now
                if now-s.gap>.65 then ended(s,now) end
            else s.gap=nil end
        elseif s.phase=="D" then
            if now-s.done>3 then discard(nil) return end
        elseif s.ended then
            if s.otherPhase=="P" and s.fresh and now-s.fresh<3 and now-s.ended<900 then s.waited=now end
            if now-(s.waited or s.ended)>45 then discard(s.destination and "arrival unconfirmed" or "no safe reunion") return end
            local stage
            if not watching and not TppDemo.IsNotPlayable() then stage=free(s) end
            if stage then
                if s.restore and s.spectator then restoreBlock(s) end
                if s.candidate~=stage then s.candidate,s.since=stage,now end
                if now-s.since>=1.15 then setPhase(s,"R",stage)
                else setPhase(s,"W") end
            else s.candidate=nil setPhase(s,"W") end
        end
        if s.host and s.otherPhase=="D" and s.fresh and s.ended and s.phase~="D" then
            complete(s,now,s.otherStage=="warp" and "partner arrived" or "partner nearby")
        end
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
