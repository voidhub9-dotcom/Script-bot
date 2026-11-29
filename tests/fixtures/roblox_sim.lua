-- Minimal, strict Roblox API simulation used to exercise the universal toolkit's logic without Roblox.
-- It models only the members the toolkit touches and raises on unknown members like the real engine does,
-- so a typo'd property name fails here. It proves control flow and cleanup against THIS model, not Roblox.
local Sim = {}
local NIL = {} -- stored for a property that exists but is currently nil

local function cross(a, b)
 return {X = a.Y * b.Z - a.Z * b.Y, Y = a.Z * b.X - a.X * b.Z, Z = a.X * b.Y - a.Y * b.X}
end

function Sim.new(toolkitSource, config)
 config = config or {}
 local world = {activated = {}, remoteLog = {}, remoteEffects = {}, promptEffects = {}, scriptSources = {}, fired = {}, connections = {}, calls = {}, notifications = {}, controls = {}, bound = {}, teleports = {}, httpLog = {}}
 local function log(name, ...) world.calls[#world.calls + 1] = {name, ...} end

 local function jsonString(str)
  return '"' .. str:gsub('[%c"\\]', function(c)
   if c == '"' then return '\\"' elseif c == '\\' then return '\\\\' end
   return string.format('\\u%04x', c:byte())
  end) .. '"'
 end
 local function encode(value)
  local t = type(value)
  if t == "string" then return jsonString(value) end
  if t == "number" then
   if value == math.floor(value) and math.abs(value) < 1e15 then return string.format("%d", value) end
   return string.format("%.14g", value)
  end
  if t == "boolean" then return tostring(value) end
  if t == "nil" then return "null" end
  if t == "table" then
   local n = 0
   for _ in pairs(value) do n = n + 1 end
   if n == 0 or #value == n then
    local out = {}
    for i = 1, #value do out[i] = encode(value[i]) end
    return "[" .. table.concat(out, ",") .. "]"
   end
   local keys = {}
   for k in pairs(value) do keys[#keys + 1] = tostring(k) end
   table.sort(keys)
   local out = {}
   for _, k in ipairs(keys) do
    local v = value[k]
    if v == nil then v = value[tonumber(k)] end
    out[#out + 1] = jsonString(k) .. ":" .. encode(v)
   end
   return "{" .. table.concat(out, ",") .. "}"
  end
  error("cannot encode " .. t)
 end
 world.json = encode

 -- ---------------------------------------------------------------- signals
 local Signal = {}
 Signal.__index = Signal
 local function newSignal(name) return setmetatable({handlers = {}, name = name}, Signal) end
 function Signal:Connect(fn)
  assert(type(fn) == "function", "Connect needs a function")
  local conn = {Connected = true, signal = self}
  function conn:Disconnect() self.Connected = false end
  conn.fn = fn
  self.handlers[#self.handlers + 1] = conn
  world.connections[#world.connections + 1] = conn
  return conn
 end
 function Signal:Fire(...)
  local copy = {}
  for i, c in ipairs(self.handlers) do copy[i] = c end
  for _, c in ipairs(copy) do if c.Connected then c.fn(...) end end
 end
 function world.liveConnections()
  local n = 0
  for _, c in ipairs(world.connections) do if c.Connected then n = n + 1 end end
  return n
 end

 -- ---------------------------------------------------------------- math types
 local V3 = {}
 V3.__index = function(t, k)
  if k == "Magnitude" then return math.sqrt(t.X * t.X + t.Y * t.Y + t.Z * t.Z) end
  if k == "Unit" then local m = t.Magnitude return V3.new(t.X / m, t.Y / m, t.Z / m) end
  return rawget(V3, k)
 end
 function V3.new(x, y, z) return setmetatable({X = x or 0, Y = y or 0, Z = z or 0}, V3) end
 function V3.Dot(a, b) return a.X * b.X + a.Y * b.Y + a.Z * b.Z end
 V3.__add = function(a, b) return V3.new(a.X + b.X, a.Y + b.Y, a.Z + b.Z) end
 V3.__sub = function(a, b) return V3.new(a.X - b.X, a.Y - b.Y, a.Z - b.Z) end
 V3.__mul = function(a, b)
  if type(a) == "number" then return V3.new(a * b.X, a * b.Y, a * b.Z) end
  if type(b) == "number" then return V3.new(a.X * b, a.Y * b, a.Z * b) end
  return V3.new(a.X * b.X, a.Y * b.Y, a.Z * b.Z)
 end
 V3.__eq = function(a, b) return a.X == b.X and a.Y == b.Y and a.Z == b.Z end
 V3.zero = V3.new(0, 0, 0)
 local V2 = {}
 V2.__index = function(t, k)
  if k == "Magnitude" then return math.sqrt(t.X * t.X + t.Y * t.Y) end
  return rawget(V2, k)
 end
 function V2.new(x, y) return setmetatable({X = x or 0, Y = y or 0}, V2) end
 V2.__sub = function(a, b) return V2.new(a.X - b.X, a.Y - b.Y) end

 local CF = {}
 CF.__index = CF
 local function makeCF(pos, look)
  local right = cross(look, {X = 0, Y = 1, Z = 0})
  local m = math.sqrt(right.X ^ 2 + right.Y ^ 2 + right.Z ^ 2)
  right = m < 1e-6 and V3.new(1, 0, 0) or V3.new(right.X / m, right.Y / m, right.Z / m)
  return setmetatable({Position = pos, LookVector = look, RightVector = right}, CF)
 end
 function CF.new(a, b)
  local look = V3.new(0, 0, -1)
  if b then
   local d = b - a
   if d.Magnitude > 1e-6 then look = d.Unit end
  end
  return makeCF(a, look)
 end
 CF.lookAt = function(from, at) return CF.new(from, at) end
 function CF:Lerp(goal, alpha)
  local pos = self.Position + (goal.Position - self.Position) * alpha
  local look = self.LookVector * (1 - alpha) + goal.LookVector * alpha
  return makeCF(pos, look.Unit)
 end
 CF.__add = function(a, b) return makeCF(a.Position + b, a.LookVector) end

 -- ---------------------------------------------------------------- enums
 local enumCache = {}
 local Enum = setmetatable({}, {__index = function(t, enumName)
  local group = setmetatable({}, {__index = function(g, itemName)
   local item = {Name = itemName, EnumType = enumName, Value = (itemName == "Camera") and 200 or 1}
   rawset(g, itemName, item)
   return item
  end})
  rawset(t, enumName, group)
  return group
 end})

 -- ---------------------------------------------------------------- instances
 local classParents = {
  Part = "BasePart", MeshPart = "BasePart", BasePart = "PVInstance", Model = "PVInstance",
  IntValue = "ValueBase", NumberValue = "ValueBase", ProximityPrompt = "Instance", ClickDetector = "Instance", TouchTransmitter = "Instance", SpawnLocation = "BasePart", Seat = "BasePart", VehicleSeat = "BasePart", StringValue = "ValueBase", BoolValue = "ValueBase",
 }
 local defaults = {
  Humanoid = {WalkSpeed = 16, JumpPower = 50, JumpHeight = 7.2, UseJumpPower = true, Health = 100,
   MaxHealth = 100, PlatformStand = false, MoveDirection = V3.new(0, 0, 0), Jump = false, __state = "Running"},
  Part = {AssemblyLinearVelocity = V3.new(0, 0, 0), Position = V3.new(0, 5, 0), CanCollide = true, CFrame = CF.new(V3.new(0, 5, 0)), Size = V3.new(2, 2, 1)},
  Model = {PrimaryPart = NIL},
  Folder = {}, Attachment = {},
  Highlight = {Adornee = NIL, FillColor = NIL, OutlineColor = NIL, FillTransparency = 0, OutlineTransparency = 0, DepthMode = NIL},
  BillboardGui = {AlwaysOnTop = false, Size = NIL, StudsOffset = NIL, Adornee = NIL},
  TextLabel = {Text = "", TextColor3 = NIL, BackgroundTransparency = 0, Size = NIL, Font = NIL, TextSize = 8, TextStrokeTransparency = 0},
  LinearVelocity = {Attachment0 = NIL, MaxForce = 0, VelocityConstraintMode = NIL, RelativeTo = NIL, VectorVelocity = V3.new(0, 0, 0)},
  AlignOrientation = {Mode = NIL, Attachment0 = NIL, MaxTorque = 0, Responsiveness = 10, CFrame = NIL},
  IntValue = {Value = 0}, ProximityPrompt = {ActionText = "", ObjectText = "", Enabled = true, HoldDuration = 1, MaxActivationDistance = 10},
  ClickDetector = {MaxActivationDistance = 10}, TouchTransmitter = {},
  TextButton = {Text = "", Visible = true, AbsoluteSize = V2.new(100, 40)}, ImageButton = {Visible = true, AbsoluteSize = V2.new(100, 40)},
  ScreenGui = {Enabled = true}, Frame = {}, Tool = {}, RemoteEvent = {}, RemoteFunction = {}, Backpack = {},
  StringValue = {Value = ""}, BoolValue = {Value = false}, NumberValue = {Value = 0}, SpawnLocation = {},
  Player = {DisplayName = "", Team = NIL, TeamColor = NIL, Character = NIL,
   CameraMaxZoomDistance = 128, CameraMinZoomDistance = 0.5, CameraMode = NIL, UserId = 0},
  Camera = {CFrame = NIL, FieldOfView = 70, ViewportSize = V2.new(1000, 800), CameraSubject = NIL},
  Service = {}, PlayerGui = {}, Terrain = {},
 }
 local function isA(class, want)
  if class == want or want == "Instance" then return true end
  local parent = classParents[class]
  while parent do
   if parent == want then return true end
   parent = classParents[parent]
  end
  return false
 end

 local methods = {}
 local Instance = {}
 local function data(obj) return rawget(obj, "__d") end
 local mt = {}
 mt.__index = function(self, key)
  local d = data(self)
  if methods[key] then return methods[key] end
  if key == "Parent" then return d.parent or nil end
  if key == "ClassName" then return d.class end
  if key == "Position" and isA(d.class, "BasePart") then return d.props.CFrame.Position end
  local v = d.props[key]
  if v ~= nil then if v == NIL then return nil end return v end
  if d.events[key] then return d.events[key] end
  for _, c in ipairs(d.children) do if c.Name == key then return c end end
  error(tostring(key) .. " is not a valid member of " .. d.class .. " \"" .. tostring(d.props.Name) .. "\"", 2)
 end
 local function detach(self)
  local d = data(self)
  if d.parent then
   local siblings = data(d.parent).children
   for i, c in ipairs(siblings) do if c == self then table.remove(siblings, i) break end end
  end
  d.parent = nil
 end
 mt.__newindex = function(self, key, value)
  local d = data(self)
  if key == "Parent" then
   detach(self)
   if value then
    d.parent = value
    local kids = data(value).children
    kids[#kids + 1] = self
    local anc = value
    while anc do
     local ev = data(anc).events.DescendantAdded
     if ev then ev:Fire(self) end
     anc = data(anc).parent
    end
   end
   return
  end
  if key == "Position" then error("Position is read-only in this simulation; set CFrame", 2) end
  if d.props[key] == nil and d.events[key] == nil then
   error(tostring(key) .. " is not a valid member of " .. d.class, 2)
  end
  local old = d.props[key]
  if value == nil then value = NIL end
  d.props[key] = value
  if key == "CFrame" and isA(d.class, "BasePart") then
   -- keep the cached position coherent
  end
  if old ~= value and d.changed[key] then d.changed[key]:Fire() end
 end
 mt.__tostring = function(self) return data(self).class .. ":" .. tostring(data(self).props.Name) end

 local function newInstance(class, name)
  local d = {class = class, props = {Name = name or class}, children = {}, events = {}, changed = {}, destroyed = false}
  local base = defaults[class] or ((class == "Part" or class == "MeshPart") and defaults.Part) or {}
  for k, v in pairs(base) do d.props[k] = v end
  if isA(class, "BasePart") then
   for k, v in pairs(defaults.Part) do if d.props[k] == nil then d.props[k] = v end end
  end
  if class == "TextButton" or class == "ImageButton" then
   d.events.Activated = newSignal(name .. ".Activated")
   d.events.MouseButton1Click = newSignal(name .. ".MouseButton1Click")
  end
  return setmetatable({__d = d}, mt)
 end
 function methods.IsA(self, want) return isA(data(self).class, want) end
 function methods.GetAttributes(self) return data(self).attrs or {} end
 function methods.GetAttribute(self, name) local a = data(self).attrs return a and a[name] end
 function methods.SetAttribute(self, name, value) local d = data(self) d.attrs = d.attrs or {} d.attrs[name] = value end
 function methods.FindFirstChild(self, name)
  for _, c in ipairs(data(self).children) do if data(c).props.Name == name then return c end end
  return nil
 end
 function methods.FindFirstChildOfClass(self, class)
  for _, c in ipairs(data(self).children) do if data(c).class == class then return c end end
  return nil
 end
 function methods.WaitForChild(self, name) return methods.FindFirstChild(self, name) end
 function methods.GetChildren(self)
  local out = {}
  for i, c in ipairs(data(self).children) do out[i] = c end
  return out
 end
 function methods.GetDescendants(self)
  local out = {}
  local function walk(o) for _, c in ipairs(data(o).children) do out[#out + 1] = c walk(c) end end
  walk(self)
  return out
 end
 function methods.IsDescendantOf(self, ancestor)
  local p = data(self).parent
  while p do if p == ancestor then return true end p = data(p).parent end
  return false
 end
 function methods.Destroy(self)
  local d = data(self)
  d.destroyed = true
  for _, c in ipairs(methods.GetChildren(self)) do methods.Destroy(c) end
  detach(self)
  world.destroyedCount = (world.destroyedCount or 0) + 1
 end
 function methods.GetPropertyChangedSignal(self, prop)
  local d = data(self)
  d.changed[prop] = d.changed[prop] or newSignal(d.class .. "." .. prop)
  return d.changed[prop]
 end
 function methods.GetState(self) return Enum.HumanoidStateType[data(self).props.__state] end
 function methods.ChangeState(self, state) data(self).props.__state = state.Name log("ChangeState", state.Name) end
 function methods.GetMouse(self) return world.mouse end
 function methods.GetFullName(self)
  local names, node = {}, self
  while node do
   table.insert(names, 1, tostring(data(node).props.Name))
   node = data(node).parent
  end
  return table.concat(names, ".")
 end
 function methods.GetAttributes(self) return data(self).attrs or {} end
 function methods.GetPlayerFromCharacter(self, model)
  for _, p in ipairs(world.playerList) do if p.Character == model then return p end end
  return nil
 end
 function methods.Activate(self) world.activated[#world.activated + 1] = self end
 function methods.EquipTool(self, tool) tool.Parent = data(self).parent end
 local function remoteCall(name)
  return function(self, ...)
   world.currentMethod = name
   if world.namecallHook then return world.namecallHook(self, ...) end
   return world.rawRemote(self, ...)
  end
 end
 for _, name in ipairs({"Teleport", "TeleportAsync", "TeleportToPlaceInstance", "TeleportToPrivateServer", "TeleportToSpawnByName", "TeleportPartyAsync"}) do
  methods[name] = remoteCall(name)
 end
 function world.rawRemote(self, ...)
  if tostring(world.currentMethod):sub(1, 8) == "Teleport" then
   world.teleportCalls = (world.teleportCalls or 0) + 1
   return nil
  end
  world.remoteLog[#world.remoteLog + 1] = {remote = tostring(data(self).props.Name), method = world.currentMethod, args = table.pack(...)}
  local effect = world.remoteEffects[self]
  if effect then effect(...) end
 end
 methods.FireServer = remoteCall("FireServer")
 methods.InvokeServer = remoteCall("InvokeServer")
 function methods.JSONEncode(self, value) return world.json(value) end
 function methods.WorldToViewportPoint(self, pos)
  return world.project(pos)
 end
 function methods.ViewportPointToRay(self, x, y)
  return {Origin = V3.new(0, 10, 0), Direction = V3.new(0, -1, 0)}
 end
 function methods.Lerp() error("not an instance method") end

 local function makeInstance(class, name, parent)
  local o = newInstance(class, name)
  if parent then o.Parent = parent end
  return o
 end
 local InstanceApi = {new = function(class) return newInstance(class) end}

 -- ---------------------------------------------------------------- world
 local workspaceObj = newInstance("Service", "Workspace")
 data(workspaceObj).props.Gravity = 196.2
 data(workspaceObj).props.CurrentCamera = NIL
 data(workspaceObj).props.Terrain = NIL
 data(workspaceObj).events.DescendantAdded = newSignal("DescendantAdded")
 function methods.Raycast(self, origin, direction, params)
  log("Raycast")
  return world.rayHit and world.rayHit(origin, direction, params) or nil
 end
 local camera = makeInstance("Camera", "Camera", workspaceObj)
 data(camera).props.CFrame = CF.new(V3.new(0, 10, 0), V3.new(0, 10, -10))
 data(workspaceObj).props.CurrentCamera = camera

 local lighting = newInstance("Service", "Lighting")
 for k, v in pairs({Brightness = 1, ClockTime = 6, FogEnd = 500, GlobalShadows = true,
   Ambient = "amb0", OutdoorAmbient = "outAmb0"}) do data(lighting).props[k] = v end

 local function service(name)
  local s = newInstance("Service", name)
  return s
 end
 local players = service("Players")
 data(players).events.PlayerRemoving = newSignal("PlayerRemoving")
 data(players).props.LocalPlayer = NIL
 function methods.GetPlayers(self)
  local out = {}
  for _, p in ipairs(world.playerList) do if data(p).parent == players then out[#out + 1] = p end end
  return out
 end
 world.playerList = {}

 local runService = service("RunService")
 data(runService).events.Heartbeat = newSignal("Heartbeat")
 data(runService).events.Stepped = newSignal("Stepped")
 function methods.BindToRenderStep(self, name, priority, fn)
  assert(type(name) == "string" and type(priority) == "number" and type(fn) == "function", "bad BindToRenderStep arguments")
  assert(world.bound[name] == nil, "render step name already bound: " .. name)
  world.bound[name] = fn
 end
 function methods.UnbindFromRenderStep(self, name) world.bound[name] = nil end
 function world.renderStep(dt)
  local names = {}
  for name in pairs(world.bound) do names[#names + 1] = name end
  table.sort(names)
  for _, name in ipairs(names) do local fn = world.bound[name] if fn then fn(dt) end end
 end
 function world.heartbeat(dt) data(runService).events.Heartbeat:Fire(dt) end
 function world.stepped(dt) data(runService).events.Stepped:Fire(0, dt) end

 local uis = service("UserInputService")
 for _, ev in ipairs({"JumpRequest", "InputBegan", "TouchTapInWorld"}) do data(uis).events[ev] = newSignal(ev) end
 data(uis).props.TouchEnabled = config.touchOnly or false
 data(uis).props.MouseEnabled = not config.touchOnly
 world.keys, world.mouseButtons = {}, {}
 world.mouseLocation = V2.new(500, 400)
 function methods.IsKeyDown(self, key) return world.keys[key] == true end
 function methods.IsMouseButtonPressed(self, button) return world.mouseButtons[button] == true end
 function methods.GetMouseLocation(self) return world.mouseLocation end

 local teleportService = service("TeleportService")
 function methods.TeleportToPlaceInstance(self, placeId, jobId, player)
  world.teleports[#world.teleports + 1] = {placeId = placeId, jobId = jobId, player = player}
 end
 local httpService = service("HttpService")
 function methods.JSONDecode(self, text)
  if world.jsonDecode then return world.jsonDecode(text) end
  error("JSONDecode not configured")
 end
 local virtualUser = service("VirtualUser")
 function methods.CaptureController(self) log("CaptureController") end
 function methods.ClickButton2(self, v) log("ClickButton2") end
 local coreGui = service("CoreGui")
 local services = {Players = players, RunService = runService, UserInputService = uis, Lighting = lighting,
  TeleportService = teleportService, HttpService = httpService, VirtualUser = virtualUser, CoreGui = coreGui}
 if config.noVirtualUser then services.VirtualUser = nil end
 world.services = services
 services.ProximityPromptService = service("ProximityPromptService")
 data(services.ProximityPromptService).events.PromptTriggered = newSignal("PromptTriggered")
 if config.pathfinding then
  -- straight two-point path unless a scenario supplies world.pathWaypoints(from, to)
  services.PathfindingService = service("PathfindingService")
  function methods.CreatePath()
   local path = {Status = Enum.PathStatus.Success}
   function path:ComputeAsync(a, b) self.a, self.b = a, b end
   function path:GetWaypoints()
    local points = world.pathWaypoints and world.pathWaypoints(self.a, self.b) or {self.a, self.b}
    local out = {}
    for i, position in ipairs(points) do out[i] = {Position = position, Action = Enum.PathWaypointAction.Walk} end
    return out
   end
   return path
  end
 end

 world.mouse = {Hit = {Position = V3.new(40, 8, -25)}}
 local replicatedStorage = service("ReplicatedStorage")
 local starterPack = service("StarterPack")
 services.ReplicatedStorage, services.StarterPack = replicatedStorage, starterPack
 world.replicatedStorage, world.starterPack = replicatedStorage, starterPack

 -- characters and players
 function world.makeCharacter(player, position)
  local char = makeInstance("Model", player.Name)
  local hum = makeInstance("Humanoid", "Humanoid", char)
  local root = makeInstance("Part", "HumanoidRootPart", char)
  data(root).props.CFrame = CF.new(position or V3.new(0, 5, 0))
  local head = makeInstance("Part", "Head", char)
  data(head).props.CFrame = CF.new((position or V3.new(0, 5, 0)) + V3.new(0, 2, 0))
  local torso = makeInstance("Part", "UpperTorso", char)
  data(torso).props.CFrame = CF.new((position or V3.new(0, 5, 0)) + V3.new(0, 1, 0))
  data(char).props.PrimaryPart = root
  char.Parent = workspaceObj
  player.Character = char
  return char, hum, root
 end
 function world.addPlayer(name, opts)
  opts = opts or {}
  local p = makeInstance("Player", name)
  local d = data(p)
  d.props.DisplayName = opts.display or name
  d.props.Team = opts.team or NIL
  d.props.TeamColor = {Color = opts.color or "teamcolor"}
  d.events.CharacterAdded = newSignal("CharacterAdded")
  d.events.Idled = newSignal("Idled")
  p.Parent = players
  world.playerList[#world.playerList + 1] = p
  if not opts.noCharacter then world.makeCharacter(p, opts.position or V3.new(10, 5, 0)) end
  return p
 end
 function world.respawn(player)
  local old = player.Character
  if old then old:Destroy() end
  player.Character = nil
  local char = world.makeCharacter(player, V3.new(0, 5, 0))
  data(player).events.CharacterAdded:Fire(char)
  return char
 end
 function world.removePlayer(player)
  data(players).events.PlayerRemoving:Fire(player)
  player:Destroy()
 end

 local me = world.addPlayer("Me", {position = V3.new(0, 5, 0)})
 data(players).props.LocalPlayer = me
 data(me).props.CameraMode = Enum.CameraMode.LockFirstPerson
 world.me = me
 world.camera, world.workspace, world.lighting = camera, workspaceObj, lighting
 function world.project(pos)
  -- simple pinhole: camera looks down -Z from (0,10,0); depth = -(z - 10) ... only used by aim tests
  local rel = pos - camera.CFrame.Position
  local depth = -rel.Z
  if depth <= 0 then return V3.new(0, 0, depth), false end
  local x = 500 + (rel.X / depth) * 500
  local y = 400 - (rel.Y / depth) * 500
  return V3.new(x, y, depth), x >= 0 and x <= 1000 and y >= 0 and y <= 800
 end

 -- ---------------------------------------------------------------- Snowy UI mock
 local function makeControl(kind, props)
  local control = {kind = kind, props = props, value = props.Default}
  function control:Get() return self.value end
  function control:Set(v)
   self.value = v
   if self.props.Callback then self.props.Callback(v) end
  end
  world.controls[#world.controls + 1] = control
  return control
 end
 local function makeSection(tab, title)
  local section = {title = title, tab = tab}
  for _, kind in ipairs({"Toggle", "Slider", "Dropdown", "Input", "Keybind", "Button"}) do
   section[kind] = function(self, props)
    assert(type(props) == "table", kind .. " needs a table")
    assert(type(props.Text) == "string", kind .. " needs Text")
    if kind == "Toggle" or kind == "Button" or kind == "Slider" or kind == "Dropdown" or kind == "Input" then
     assert(type(props.Callback) == "function", kind .. " " .. props.Text .. " needs Callback")
    end
    if kind == "Slider" then assert(props.Min and props.Max and props.Default, "Slider " .. props.Text .. " needs Min/Max/Default") end
    if kind == "Dropdown" then assert(type(props.Options) == "table", "Dropdown needs Options") end
    return makeControl(kind, props)
   end
  end
  function section:Label(text) assert(type(text) == "string") world.labels = world.labels or {} world.labels[#world.labels + 1] = text return {} end
  function section:Divider() return {} end
  return section
 end
 local window = {destroyed = false, tabs = {}}
 function window:Tab(props)
  assert(type(props.Name) == "string", "Tab needs Name")
  local tab = {name = props.Name, sections = {}}
  function tab:Section(sectionProps)
   local s = makeSection(tab, sectionProps.Title)
   tab.sections[#tab.sections + 1] = s
   return s
  end
  window.tabs[#window.tabs + 1] = tab
  return tab
 end
 function window:Notify(props)
  assert(props.Type == "info" or props.Type == "success" or props.Type == "warning" or props.Type == "error", "bad Notify type " .. tostring(props.Type))
  world.notifications[#world.notifications + 1] = props
 end
 function window:SetKeybind(key) log("SetKeybind") end
 function window:Destroy() self.destroyed = true end
 local library = {Window = function(self, props) assert(type(props.Subtitle) == "string") world.windowProps = props return window end}
 world.window, world.library = window, library
 function world.control(text)
  for _, c in ipairs(world.controls) do if c.props.Text == text then return c end end
  error("no control named " .. text)
 end

 -- ---------------------------------------------------------------- executor environment
 local genv = {}
 world.genv = genv
 local globals = {
  game = nil, workspace = workspaceObj, Instance = InstanceApi, Enum = Enum, Vector3 = V3, Vector2 = V2, CFrame = CF,
  Color3 = {fromRGB = function(r, g, b) return string.format("rgb(%d,%d,%d)", r, g, b) end},
  UDim2 = {new = function(...) return {...} end},
  RaycastParams = {new = function() return {FilterType = false, FilterDescendantsInstances = {}} end},
  getgenv = function() return genv end,
  loadstring = function(text) return load(text) end,
  warn = function(...) world.warnings = world.warnings or {} local t = {} for i = 1, select("#", ...) do t[i] = tostring((select(i, ...))) end world.warnings[#world.warnings + 1] = table.concat(t, " ") end,
  print = function(...) world.prints = world.prints or {} local t = {} for i = 1, select("#", ...) do t[i] = tostring((select(i, ...))) end world.prints[#world.prints + 1] = table.concat(t, " ") end,
  task = {
   wait = function() if world.onWait then world.onWait() end return 0.03 end,
   spawn = function(fn, ...) local co = coroutine.create(fn) local ok, err = coroutine.resume(co, ...) if not ok then error(err, 0) end return co end,
   delay = function(_, fn, ...) fn(...) end,
   defer = function(fn, ...) local co = coroutine.create(fn) local ok, err = coroutine.resume(co, ...) if not ok then error(err, 0) end return co end,
  },
  settings = function() return {Rendering = world.rendering} end,
  fireproximityprompt = (not config.noFire) and function(prompt)
   world.fired[#world.fired + 1] = {"prompt", prompt}
   local effect = world.promptEffects[prompt]
   if effect then effect() end
   data(services.ProximityPromptService).events.PromptTriggered:Fire(prompt, world.me)
  end or nil,
  -- the executor's script readers; scenarios put source text in world.scriptSources[instance]
  getscripts = (not config.noScripts) and function()
   local out = {}
   for inst in pairs(world.scriptSources) do out[#out + 1] = inst end
   table.sort(out, function(a, b) return tostring(a) < tostring(b) end)
   return out
  end or nil,
  getloadedmodules = (not config.noScripts) and function() return {} end or nil,
  decompile = (not config.noScripts and not config.noDecompile) and function(inst)
   local source = world.scriptSources[inst]
   if source == nil then error("no source") end
   return source
  end or nil,
  writefile = (not config.noFiles) and function(name, text) world.files = world.files or {} world.files[name] = text end or nil,
  readfile = (not config.noFiles) and function(name)
   local text = world.files and world.files[name]
   if text == nil then error("no such file: " .. tostring(name)) end
   return text
  end or nil,
  fireclickdetector = (not config.noFire) and function(cd) world.fired[#world.fired + 1] = {"click", cd} end or nil,
  firetouchinterest = (not config.noFire) and function(a, b, state) world.fired[#world.fired + 1] = {"touch", b, state} end or nil,
  typeof = function(v)
   local t = type(v)
   if t ~= "table" then return t end
   local meta = getmetatable(v)
   if meta == mt then return "Instance" end
   if meta == V3 then return "Vector3" end
   if meta == V2 then return "Vector2" end
   if meta == CF then return "CFrame" end
   return "table"
  end,
  hookmetamethod = function(obj, name, handler)
   world.hooked = {obj = obj, name = name}
   world.namecallHook = handler
   return function(self, ...) return world.rawRemote(self, ...) end
  end,
  getnamecallmethod = function() return world.currentMethod end,
  getconnections = function(signal)
   local out = {}
   for _, c in ipairs(signal.handlers) do
    if c.Connected then out[#out + 1] = {Fire = function() c.fn() end} end
   end
   return out
  end,
  identifyexecutor = function() return "SimExecutor" end,
  setclipboard = function(text) world.clipboard = text end,
  math = math, string = string, table = table, os = os, pairs = pairs, ipairs = ipairs, pcall = pcall, error = error,
  assert = assert, type = type, tostring = tostring, tonumber = tonumber, select = select, setmetatable = setmetatable,
  next = next, rawget = rawget, unpack = table.unpack,
 }
 world.rendering = setmetatable({QualityLevel = Enum.QualityLevel.Automatic}, {})
 if config.drawing ~= false then
  globals.Drawing = {new = function(kind)
   local c = {kind = kind, removed = false, Visible = false}
   function c:Remove() self.removed = true end
   world.circle = c
   return c
  end}
 end
 if config.gethui then globals.gethui = function() return world.hui end world.hui = service("HiddenUI") end

 local gameObj = newInstance("Service", "Game")
 data(gameObj).props.PlaceId = config.placeId or 123
 data(gameObj).props.JobId = "job-current"
 data(gameObj).props.GameId = 777
 data(gameObj).events.Loaded = newSignal("Loaded")
 function methods.IsLoaded(self) return true end
 function methods.GetService(self, name)
  local s = services[name]
  if s then return s end
  if name == "Workspace" then return workspaceObj end
  error("service " .. name .. " is not available")
 end
 function methods.HttpGet(self, url)
  world.httpLog[#world.httpLog + 1] = url
  if url:find("games.roblox.com", 1, true) then return world.serverList or "{}" end
  if url:find("Snowy", 1, true) or url:find("snowy", 1, true) then
   if config.libraryFails then error("HttpGet failed") end
   return "return ..."
  end
  error("unexpected url " .. url)
 end
 globals.game = gameObj
 globals.loadstring = function(text)
  if text == "return ..." then return function() return library end end
  return load(text)
 end

 setmetatable(globals, {__index = function(_, k) return nil end})
 local fn, err = load(toolkitSource, "=toolkit", "t", globals)
 assert(fn, tostring(err))
 world.run = function() return pcall(fn) end
 -- run extra Lua (profile start/status/page chunks) inside this world; returns the values it returns
 world.exec = function(code)
  local chunk, cerr = load(code, "=exec", "t", globals)
  if not chunk then error("exec compile: " .. tostring(cerr)) end
  local packed = table.pack(chunk())
  local out = {}
  for i = 1, packed.n do out[i] = packed[i] end
  return out
 end
 world.Enum, world.V3, world.V2, world.CF = Enum, V3, V2, CF
 world.newPart = function(name, pos, parent) local p = makeInstance("Part", name, parent or workspaceObj) data(p).props.CFrame = CF.new(pos) return p end
 world.makeInstance = makeInstance
 world.data = data
 return world
end

return Sim
