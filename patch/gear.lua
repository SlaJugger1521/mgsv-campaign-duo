-- Campaign Duo 0.2.4-test. Only confirmed extractions of named field objects.
do
  local channel,limit="duo_loot1",60
  local function log(text) pcall(Dynamite.Log,"duo: loot "..text) end
  local types=TppGameObject or {}
  local box=types.GAME_OBJECT_TYPE_FULTONABLE_CONTAINER
  -- The 115 ordinary material slots registered by the retail game. Mission
  -- equipment (including the lab containers) has its own objective handlers.
  local slots={
    bananaSouth=2,bridge=7,chicoVilWest=2,citadel=11,citadelSouth=3,commFacility=2,
    diamond=6,diamondSouth=2,diamondWest=5,enemyBase=8,factorySouth=2,flowStation=6,
    hill=5,hillNorth=4,hillSouth=2,hillWest=4,outland=1,pfCamp=15,powerPlant=4,
    remnants=3,savannahEast=2,sovietBase=13,swamp=4,tent=2,
  }
  local variants={
    E={types.GAME_OBJECT_TYPE_MACHINEGUN,1845465265,"RESOURCE_ID_EMPLACEMENT_GUN_EAST"},
    W={types.GAME_OBJECT_TYPE_MACHINEGUN,2207998916,"RESOURCE_ID_EMPLACEMENT_GUN_WEST"},
    M={types.GAME_OBJECT_TYPE_MORTAR,1187982616,"RESOURCE_ID_MORTAR_NORMAL"},
    A={types.GAME_OBJECT_TYPE_GATLINGGUN,3601635493,"RESOURCE_ID_ANTI_AIR_GATLING_GUN_EAST"},
    B={types.GAME_OBJECT_TYPE_GATLINGGUN,20562949,"RESOURCE_ID_ANTI_AIR_GATLING_GUN_WEST"},
    C={box},R={box},
  }
  local function mapped(v)
    local entry=variants[v]
    if not entry or not entry[1] then return end
    if v=="C" or v=="R" then return entry end
    local ids=TppTerminal.GIMMICK_RESOURCE_ID_TABLE
    local mb=TppMotherBaseManagementConst
    if ids and mb and mb[entry[3]] and ids[entry[2]]==mb[entry[3]] then return entry end
  end
  local function kind(resource)
    if type(resource)~="number" then return end
    if resource<0 then resource=resource+4294967296 end
    for v,row in pairs(variants) do
      if row[2]==resource and mapped(v) then return v end
    end
  end
  local function validName(key)
    return type(key)=="string" and #key<=50 and key:match("^[%w_]+$")~=nil
  end
  local function fieldContainer(key,info)
    local area,n=key:match("^(%w+)_cntn(%d%d%d)$")
    if not area or not slots[area] or tonumber(n)<1 or tonumber(n)>slots[area] or
       info.dataSetName:find("/mission2/",1,true) then return false end
    if mvars.gim_questTargetList then
      for _,t in pairs(mvars.gim_questTargetList) do
        if type(t)=="table" and t.gimmickId==key then return false end
      end
    end
    return true
  end
  -- The peer supplies neither an object id nor a resource amount. Resolve its
  -- name against both directions of this map's own identifier index.
  local function lookup(key,v)
    if not validName(key) then return end
    local row=mapped(v)
    local info=mvars.gim_identifierParamTable and mvars.gim_identifierParamTable[key]
    if not row or not info or info.type~=row[1] or type(info.locatorName)~="string" or
       type(info.dataSetName)~="string" or info.locatorName=="" or info.dataSetName=="" then return end
    if info.type==box and not fieldContainer(key,info) then return end
    local loc=Fox.StrCode32(info.locatorName)
    local path=Fox.PathFileNameCode32(info.dataSetName)
    local byType=mvars.gim_identifierTable and mvars.gim_identifierTable[info.type]
    if not loc or not path or not byType or not byType[loc] or byType[loc][path]~=key then return end
    return info,loc,path
  end
  local function identify(id,loc,path,v)
    if not v or not id or id==GameObject.NULL_ID or not loc or not path then return end
    local key=TppGimmick.GetGimmickID(id,loc,path)
    local info,l,p=lookup(key,v)
    if info and l==loc and p==path and GameObject.GetTypeIndex(id)==info.type then return key end
  end
  local function active()
    local pick=e.duoDeployment
    if type(pick)~="string" or #pick>112 or not TppMain.IsCoop(vars.missionCode) or
        e.DynamiteParseSelect(pick)~=vars.missionCode or e.IsFOBMission(vars.missionCode) then return end
    if mvars.duoClosing or mvars.mis_isReserveMissionClear or mvars.mis_isAborting or
       mvars.mis_isReserveGameOver or svars.mis_isDefiniteGameOver or svars.mis_isDefiniteMissionClear or
       mvars.mis_missionStateIsNotInGame or not Dynamite.HasLobbyPartner() or Dynamite.GetMemberCount()~=2 then return end
    return pick
  end
  local function publish(st,now)
    if now<st.sendAt then return end
    local msg=st.tag..table.concat(st.list)
    if #msg>3500 then return end
    if Dynamite.SetLobbyMemberData(channel,msg) then st.sendAt=now+4 else st.sendAt=now+.5 end
  end
  local originals,guards={},{}
  local common,container="OnFultonGimmickCommon","OnFultonContainer"
  local function handler(v)
    if v=="C" or v=="R" then return container end
    return common
  end
  local function record(which,id,loc,path,resource,player,reduced)
    local st=mvars and mvars.duoGuns
    if not st or st.code~=vars.missionCode or st.pick~=e.duoDeployment or
       mvars.trm_isSkipAddResourceToTempBuffer or not TppMain.IsCoop(vars.missionCode) then return end
    local v
    if which==container then v=reduced==1 and "R" or "C" else v=kind(resource) end
    local key=identify(id,loc,path,v)
    if not key then return end
    if st.claimed[key] then
      log("duplicate "..key)
      return true
    end
    -- Reserve before entering the game. A failure after a buffer write must
    -- never be retried as another award.
    st.claimed[key]="game"
    local pending=mvars.trm_fultonInfo and mvars.trm_fultonInfo[id]
    if pending and not (mvars.trm_fultonFaileEndInfo and mvars.trm_fultonFaileEndInfo[id]) then
      st.seen[key]={v=v,event=pending,player=player}
    end
    if player~=nil and not Tpp.IsLocalPlayer(player) then st.hide[key]={v=v} end
    return false,v
  end
  local function install(which)
    if guards[which] then return TppTerminal[which]==guards[which] end
    local native=TppTerminal[which]
    if type(native)~="function" then return false end
    local function guard(id,loc,path,resource,extra,player,reduced,...)
      local ok,duplicate,v=pcall(record,which,id,loc,path,resource,player,reduced)
      if ok and duplicate then return end
      if ok and v and which==common then resource=variants[v][2] end
      return native(id,loc,path,resource,extra,player,reduced,...)
    end
    originals[which],guards[which]=native,guard
    TppTerminal[which]=guard
    return TppTerminal[which]==guard
  end
  -- Invoked by TppMain only after TppTerminal consumed the exact Fulton and
  -- FultonInfo pair. A remote submission never goes through these callbacks.
  function e.DuoGunEvent(id,info)
    if not info or info[1]~=id or not mvars.trm_fultonInfo or mvars.trm_fultonInfo[id] then return end
    local st=mvars.duoGuns
    if not st or st.pick~=active() or st.code~=vars.missionCode or mvars.trm_isSkipAddResourceToTempBuffer then return end
    if not Tpp.IsFultonContainer(id) and not Tpp.IsFultonableGimmick(id) then return end
    local k=TppGimmick.GetGimmickID(id,info[2],info[3])
    local seen=k and st.seen[k]
    if not seen or seen.event~=info or st.claimed[k]~="game" or st.sent[k] then return end
    st.seen[k]=nil
    if not Tpp.IsLocalPlayer(seen.player) then return end
    local v=seen.v
    if identify(id,info[2],info[3],v)~=k or (handler(v)==common and kind(info[4])~=v) then return end
    if #st.list>=limit then log("list full") return end
    st.sent[k]=v
    st.list[#st.list+1]=v..k..";"
    st.sendAt=0
    log("local "..v.." "..k)
    if Time and Time.GetRawElapsedTimeSinceStartUp then publish(st,Time.GetRawElapsedTimeSinceStartUp()) end
  end
  local function receive(st,msg,now)
    if type(msg)~="string" or #msg>3500 or msg:sub(1,#st.tag)~=st.tag then return end
    local body=msg:sub(#st.tag+1)
    local parsed,n={},0
    while body~="" do
      local v,k,tail=body:match("^([EWMABCR])([%w_]+);(.*)$")
      if not k or not validName(k) or parsed[k] or n>=limit then return end
      n=n+1
      parsed[k]=v
      body=tail
    end
    for k,v in pairs(parsed) do
      if not st.received[k] and st.total<limit and lookup(k,v) then
        st.received[k]=v
        st.total=st.total+1
        st.pending[k]={v=v,at=now}
      end
    end
  end
  local function resolve(k,v)
    local info,loc,path=lookup(k,v)
    if not info then return end
    local loaded,id=TppGimmick.GetGameObjectId(k)
    if loaded and id and id~=GameObject.NULL_ID then
      if identify(id,loc,path,v)~=k then return end
      return true,id,loc,path
    end
    if loaded==false or id==GameObject.NULL_ID then return false,nil,loc,path end
  end
  local function deliver(id,k,v,loc,path,peer)
    if handler(v)==container then
      if id then
        originals[container](id,loc,path,nil,nil,peer,v=="R" and 1 or 0)
      else
        -- Off-screen container. Use the same non-FOB terminal buffer by its
        -- exact local name. Never use the game's fallback for an unknown id.
        Gimmick.CallFindContainerResourceLog(k,v=="R")
        TppMotherBaseManagement.AddTempGimmickResource{gimmickName=k,reduceAmount=v=="R"}
      end
    else
      originals[common](id,loc,path,variants[v][2],nil,peer)
    end
  end
  local function tryMirror(st,k,item,now)
    local v=item.v
    if st.claimed[k] then
      st.pending[k]=nil
      if st.claimed[k]=="game" and not st.sent[k] and not st.hide[k] then st.hide[k]={v=v} end
      return
    end
    local which=handler(v)
    if mvars.trm_isSkipAddResourceToTempBuffer or TppTerminal[which]~=guards[which] then return end
    local loaded,id,loc,path=resolve(k,v)
    if loaded==nil then return end
    if id and mvars.trm_fultonInfo and mvars.trm_fultonInfo[id] and now-item.at<2 then return end
    if not loaded and which==common and now-item.at<3 then return end
    local peer=Dynamite.IsHost() and 1 or 0
    if not TppTerminal.CheckAddTempBuffer(peer) then return end
    st.pending[k]=nil
    st.claimed[k]="peer"
    local ok=pcall(deliver,id,k,v,loc,path,peer)
    if not ok then log("terminal error "..k) return end
    st.hide[k]={v=v}
    log("peer buffer "..v.." "..k)
  end
  local function hide(k,item)
    local loaded,id=resolve(k,item.v)
    if not loaded then item.id=nil return end
    if item.id==id then return end
    local ok=pcall(TppGimmick.Hide,k)
    if ok then item.id=id end
    if not item.logged or ok then log((ok and "hide request " or "hide error ")..k) end
    item.logged=true
  end
  local function update(now)
    local pick=active()
    if not pick then return end
    local st=mvars.duoGuns
    if not st or st.pick~=pick then
      if type(TppGimmick.GetGameObjectId)~="function" or type(TppGimmick.Hide)~="function" or
         type(TppGimmick.GetGimmickID)~="function" or not install(common) or not install(container) then
        if not mvars.duoGunWarning then log("terminal unavailable") mvars.duoGunWarning=true end
        return
      end
      st={code=vars.missionCode,pick=pick,tag=pick.."|",claimed={},seen={},pending={},hide={},
          sent={},received={},list={},sendAt=0,total=0}
      mvars.duoGuns=st
      log("active")
    end
    publish(st,now)
    if not e.CheckMissionState(false,false,false,false) then return end
    receive(st,Dynamite.GetPartnerMemberData(channel),now)
    for k,item in pairs(st.pending) do tryMirror(st,k,item,now) end
    for k,item in pairs(st.hide) do hide(k,item) end
  end
  function e.DuoGunTick(now)
    if now<(mvars.duoGunNext or 0) then return end
    mvars.duoGunNext=now+.35
    local ok,err=pcall(update,now)
    if not ok and not mvars.duoGunWarning then
      mvars.duoGunWarning=true
      log("warning "..tostring(err))
    end
  end
end
function e.DuoSessionNotice(message)
  if TppMain.IsCoop(vars.missionCode) and not mvars.mis_isAborting and not mvars.mis_isReserveGameOver
      and not svars.mis_isDefiniteGameOver and (mvars.duoClosing or
        (svars.mis_isDefiniteMissionClear and mvars.mis_isReserveMissionClear)) then
    if not mvars.duoEndNotice then
      mvars.duoEndNotice=true
      TppUiCommand.AnnounceLogView("Mission complete. Co-op session ended.")
    end
    return
  end
  TppUiCommand.AnnounceLogView(message)
end
