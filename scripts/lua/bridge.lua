-- bridge.lua -- TCP bridge for gemma-plays-emerald
--
-- Listens on TCP 127.0.0.1:8888 with a tiny line-based text protocol.
-- Request:  <CMD>\t<ARG1>\t<ARG2>...\n
-- Response: OK\t<VAL1>\t<VAL2>...\n  or  ERR\t<MESSAGE>\n
--
-- Commands (all addresses in hex, lengths in decimal):
--   PING                              -> OK\t<gameTitle>
--   R8 <addr_hex>                     -> OK\t<u8_hex>
--   R16 <addr_hex>                    -> OK\t<u16_hex>
--   R32 <addr_hex>                    -> OK\t<u32_hex>
--   RN <addr_hex> <len_dec>           -> OK\t<bytes_hex>
--   SCREEN <path>                     -> OK\t<path>
--   PRESS <btns_comma> <hold> <rel>   -> OK (replied after hold+rel frames)
--   WAIT <frames_dec>                 -> OK (replied after N frames)
--
-- Usage:
--   1. Open mGBA and load rom/emerald.gba
--   2. Tools -> Scripting -> Load script -> this file
--   (or launch with: /opt/homebrew/bin/mgba --script scripts/lua/bridge.lua rom/emerald.gba)

local PORT = 8888

local BUTTONS = {
  a = 0, b = 1, select = 2, start = 3,
  right = 4, left = 5, up = 6, down = 7,
  r = 8, l = 9,
}

local server = nil
local client = nil
local recv_buf = ""
local pending = nil  -- {phase="hold"/"release"/"wait", ...}

local function log(msg)
  if console and console.log then
    console:log("[bridge] " .. tostring(msg))
  end
end

local function split(s, sep)
  local parts = {}
  local i = 1
  while true do
    local j = string.find(s, sep, i, true)
    if not j then
      parts[#parts + 1] = string.sub(s, i)
      break
    end
    parts[#parts + 1] = string.sub(s, i, j - 1)
    i = j + 1
  end
  return parts
end

local function button_mask(spec)
  local mask = 0
  if not spec or spec == "" or spec == "-" then return 0 end
  for _, name in ipairs(split(spec, ",")) do
    local bit = BUTTONS[string.lower(name)]
    if bit then
      mask = mask | (1 << bit)
    end
  end
  return mask
end

local function send_raw(line)
  if not client then return end
  local ok, err = pcall(function() client:send(line) end)
  if not ok then
    log("send failed: " .. tostring(err))
  end
end

local function send_ok(parts)
  if parts and #parts > 0 then
    send_raw("OK\t" .. table.concat(parts, "\t") .. "\n")
  else
    send_raw("OK\n")
  end
end

local function send_err(msg)
  send_raw("ERR\t" .. tostring(msg) .. "\n")
end

local function bytes_to_hex(addr, len)
  local out = {}
  for i = 0, len - 1 do
    out[#out + 1] = string.format("%02x", emu:read8(addr + i))
  end
  return table.concat(out)
end

local function parse_hex(s)
  return tonumber(s, 16)
end

-- Synchronous handlers reply immediately. Async handlers (PRESS, WAIT)
-- set `pending` and reply from tick_pending() when done.
local function handle_line(line)
  local parts = split(line, "\t")
  local cmd = parts[1]
  if not cmd or cmd == "" then return end

  if cmd == "PING" then
    local title = ""
    if emu and emu.getGameTitle then
      local ok, t = pcall(function() return emu:getGameTitle() end)
      if ok and t then title = t end
    end
    send_ok({ title })
  elseif cmd == "R8" then
    local addr = parse_hex(parts[2])
    send_ok({ string.format("%02x", emu:read8(addr)) })
  elseif cmd == "R16" then
    local addr = parse_hex(parts[2])
    send_ok({ string.format("%04x", emu:read16(addr)) })
  elseif cmd == "R32" then
    local addr = parse_hex(parts[2])
    send_ok({ string.format("%08x", emu:read32(addr)) })
  elseif cmd == "RN" then
    local addr = parse_hex(parts[2])
    local len = tonumber(parts[3]) or 0
    send_ok({ bytes_to_hex(addr, len) })
  elseif cmd == "SCREEN" then
    local path = parts[2] or "/tmp/mgba_gpe_screen.png"
    local ok, err = pcall(function() emu:screenshot(path) end)
    if ok then send_ok({ path }) else send_err(tostring(err)) end
  elseif cmd == "PRESS" then
    local mask = button_mask(parts[2] or "")
    local hold = tonumber(parts[3]) or 10
    local rel = tonumber(parts[4]) or 5
    pending = { phase = "hold", mask = mask, hold = hold, release = rel, started = false }
  elseif cmd == "WAIT" then
    local frames = tonumber(parts[2]) or 1
    pending = { phase = "wait", frames = frames }
  else
    send_err("unknown command: " .. tostring(cmd))
  end
end

local function tick_pending()
  if not pending then return end
  if pending.phase == "hold" then
    if not pending.started then
      if pending.mask ~= 0 then emu:addKeys(pending.mask) end
      pending.started = true
    end
    pending.hold = pending.hold - 1
    if pending.hold <= 0 then
      if pending.mask ~= 0 then emu:clearKeys(pending.mask) end
      pending.phase = "release"
    end
  elseif pending.phase == "release" then
    pending.release = pending.release - 1
    if pending.release <= 0 then
      send_ok()
      pending = nil
    end
  elseif pending.phase == "wait" then
    pending.frames = pending.frames - 1
    if pending.frames <= 0 then
      send_ok()
      pending = nil
    end
  end
end

local function poll_accept()
  if not server or client then return end
  local new_client = nil
  local ok, err = pcall(function()
    new_client = server:accept()
  end)
  if ok and new_client then
    client = new_client
    recv_buf = ""
    log("client connected")
  end
end

local function poll_client()
  if not client then return end
  local data = nil
  local ok, err = pcall(function()
    data = client:receive(4096)
  end)
  if not ok then
    log("recv error: " .. tostring(err))
    pcall(function() client:close() end)
    client = nil
    recv_buf = ""
    pending = nil
    return
  end
  if data == nil then
    return  -- nothing pending, non-blocking
  end
  if #data == 0 then
    log("client closed")
    pcall(function() client:close() end)
    client = nil
    recv_buf = ""
    pending = nil
    return
  end
  recv_buf = recv_buf .. data
  while true do
    local nl = string.find(recv_buf, "\n", 1, true)
    if not nl then break end
    local line = string.sub(recv_buf, 1, nl - 1)
    recv_buf = string.sub(recv_buf, nl + 1)
    line = string.gsub(line, "\r$", "")
    if #line > 0 then
      local ok2, err2 = pcall(handle_line, line)
      if not ok2 then send_err(tostring(err2)) end
    end
    -- If a handler set `pending`, stop draining until it completes so we
    -- don't reorder requests.
    if pending then break end
  end
end

local function on_frame()
  if pending then
    tick_pending()
  else
    poll_accept()
    poll_client()
  end
end

local function start()
  local s, err = nil, nil
  local ok = pcall(function()
    s, err = socket.bind("127.0.0.1", PORT)
  end)
  if not ok or not s then
    log("bind failed on port " .. PORT .. ": " .. tostring(err))
    return
  end
  local ok2, err2 = pcall(function()
    s:listen()
  end)
  if not ok2 then
    log("listen failed: " .. tostring(err2))
    return
  end
  server = s
  log("listening on 127.0.0.1:" .. PORT)
end

start()
if callbacks and callbacks.add then
  callbacks:add("frame", on_frame)
else
  log("warning: callbacks API unavailable; frame tick will not run")
end
