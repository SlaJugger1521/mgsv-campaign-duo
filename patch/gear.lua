-- Campaign Duo 0.2.1 test. Exchange only named, mounted machine guns in one deployment.
do
  local channel = "duo_mg1"
  local EAST, WEST = 1845465265, 2207998916
  local function variant(x)
    if x == EAST then return "E" end
    if x == WEST or x == WEST-4294967296 then return "W" end
  end
  local function validName(key)
    return type(key)=="string" and #key<=50 and key:match("^[%w_]+$")~=nil
  end
  local function lookup(key)
    if not validName(key) then return end
    local info = mvars.gim_identifierParamTable and mvars.gim_identifierParamTable[key]
    if not info or not info.type or info.type~=TppGameObject.GAME_OBJECT_TYPE_MACHINEGUN or
       type(info.locatorName)~="string" or type(info.dataSetName)~="string" then return end
    return info
  end
  local function identify(id,locator,data)
    if not Tpp.IsMachineGun(id) then return end
    local name=TppGimmick.GetGimmickID(id,locator,data)
    if lookup(name) then return name end
  end
  local function supported()
    local t,c=TppTerminal.GIMMICK_RESOURCE_ID_TABLE,TppMotherBaseManagementConst
    return t and c and c.RESOURCE_ID_EMPLACEMENT_GUN_EAST and c.RESOURCE_ID_EMPLACEMENT_GUN_WEST
      and t[EAST]==c.RESOURCE_ID_EMPLACEMENT_GUN_EAST and t[WEST]==c.RESOURCE_ID_EMPLACEMENT_GUN_WEST
      and type(TppTerminal.OnFultonGimmickCommon)=="function" and type(TppGimmick.Hide)=="function"
      and type(TppGimmick.GetGameObjectId)=="function" and type(TppGimmick.GetGimmickID)=="function"
  end
  local native,guard
  local function ensureGuard()
    if guard then return guard==TppTerminal.OnFultonGimmickCommon end
    if not supported() then return false end
    native=TppTerminal.OnFultonGimmickCommon
    guard=function(id,loc,data,resource,extra,player,...)
      local state=mvars and mvars.duoGuns
      if state and state.code==vars.missionCode and variant(resource) then
        local ok,k=pcall(identify,id,loc,data)
        if ok and k then
          if state.claimed[k] then
            Dynamite.Log("duo: mg already processed "..k)
            return
          end
          if not mvars.trm_isSkipAddResourceToTempBuffer then
            state.claimed[k]="game"
            state.seen[k]=variant(resource)
          end
        end
      end
      return native(id,loc,data,resource,extra,player,...)
    end
    TppTerminal.OnFultonGimmickCommon=guard
    return TppTerminal.OnFultonGimmickCommon==guard
  end
  local function publish(st,now)
    if now<st.sendAt then return end
    local msg=st.tag
    for _,v in ipairs(st.list) do msg=msg..v..";" end
    if #msg>3500 then return end
    if Dynamite.SetLobbyMemberData(channel,msg) then st.sendAt=now+5 else st.sendAt=now+1 end
  end
  -- Called only after both native messages have been consumed. Never resend a mirrored event.
  function e.DuoGunEvent(id,info)
    if not info or info[1]~=id or not Tpp.IsMachineGun(id) then return end
    if not mvars.trm_fultonInfo or mvars.trm_fultonInfo[id] then return end
    local st=mvars.duoGuns
    if not st or st.code~=vars.missionCode or st.pick~=e.duoDeployment then
      Dynamite.Log("duo: mg no active pair")
      return
    end
    local key=identify(id,info[2],info[3])
    if not key then Dynamite.Log("duo: mg unknown emplacement") return end
    if st.claimed[key]=="peer" or st.sent[key] then return end
    local v=variant(info[4])
    if not v or st.seen[key]~=v then
      st.claimed[key]="unverified"
      Dynamite.Log("duo: mg skipped unverified delivery "..key)
      return
    end
    if #st.list>=60 then return end
    st.sent[key]=true
    st.list[#st.list+1]=v..key
    st.sendAt=0
    Dynamite.Log("duo: mg local "..key)
  end
  local function receive(st,msg)
    if type(msg)~="string" or #msg>3500 or msg:sub(1,#st.tag)~=st.tag then return end
    local body=msg:sub(#st.tag+1)
    local parsed,n={},0
    while body~="" do
      local v,k,tail=body:match("^([EW])([%w_]+);(.*)$")
      if not k or not validName(k) or parsed[k] or n>=60 then return end
      n=n+1
      parsed[k]=v
      body=tail
    end
    for k,v in pairs(parsed) do
      if not st.claimed[k] and not st.pending[k] and lookup(k) and st.total<60 then
        st.pending[k]=v
        st.total=st.total+1
      end
    end
  end
  local function tryMirror(st,k,v)
    if st.claimed[k] then st.pending[k]=nil return end
    local data=lookup(k)
    if not data or mvars.trm_isSkipAddResourceToTempBuffer then return end
    local loaded,id=TppGimmick.GetGameObjectId(k)
    if not loaded or not id or id==GameObject.NULL_ID or not Tpp.IsMachineGun(id) then return end
    if mvars.trm_fultonInfo and mvars.trm_fultonInfo[id] then return end
    local loc=Fox.StrCode32(data.locatorName)
    local path=Fox.PathFileNameCode32(data.dataSetName)
    if identify(id,loc,path)~=k then return end
    if guard~=TppTerminal.OnFultonGimmickCommon or not supported() then return end
    -- Reserve first. Retrying after a Lua failure could duplicate a reward.
    st.pending[k]=nil
    st.claimed[k]="peer"
    local peer=Dynamite.IsHost() and 1 or 0
    local ok=pcall(native,id,loc,path,v=="E" and EAST or WEST,nil,peer)
    if not ok then Dynamite.Log("duo: mg terminal error "..k) return end
    st.hide[k]=id
    Dynamite.Log("duo: mg peer request "..k)
  end
  local function update(now)
    local pick=e.duoDeployment
    if not pick or not TppMain.IsCoop(vars.missionCode) or e.DynamiteParseSelect(pick)~=vars.missionCode then return end
    if mvars.mis_isReserveMissionClear or mvars.mis_isAborting or mvars.mis_isReserveGameOver or
        svars.mis_isDefiniteGameOver or svars.mis_isDefiniteMissionClear or mvars.mis_missionStateIsNotInGame then return end
    if not Dynamite.HasLobbyPartner() or Dynamite.GetMemberCount()~=2 then return end
    local st=mvars.duoGuns
    if not st or st.pick~=pick then
      if not ensureGuard() then
        if not mvars.duoGunWarning then
          mvars.duoGunWarning=true
          Dynamite.Log("duo: mg unsupported local functions, no changes")
        end
        return
      end
      st={code=vars.missionCode,pick=pick,tag=pick.."|",claimed={},seen={},pending={},hide={},sent={},list={},sendAt=0,total=0}
      mvars.duoGuns=st
      Dynamite.Log("duo: mg active")
    end
    if not e.CheckMissionState(false,false,false,false) then return end
    publish(st,now)
    local msg=Dynamite.GetPartnerMemberData(channel)
    receive(st,msg)
    for k,v in pairs(st.pending) do tryMirror(st,k,v) end
    for k,old in pairs(st.hide) do
      local loaded,id=TppGimmick.GetGameObjectId(k)
      if not loaded then st.hide[k]=false
      elseif id and id~=GameObject.NULL_ID and Tpp.IsMachineGun(id) and (old==false or type(old)=="number" or old.id~=id) then
        st.hide[k]={id=id}
        local ok=pcall(TppGimmick.Hide,k)
        Dynamite.Log((ok and "duo: mg hide request " or "duo: mg hide error ")..k)
      end
    end
  end
  function e.DuoGunTick(now)
    if now<(mvars.duoGunNext or 0) then return end
    mvars.duoGunNext=now+0.35
    local ok,err=pcall(update,now)
    if not ok and not mvars.duoGunWarning then
      mvars.duoGunWarning=true
      Dynamite.Log("duo: mg warning "..tostring(err))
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
