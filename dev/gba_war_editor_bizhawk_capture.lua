-- GBA《三国志 IV》玩家战前编成 editor `0x080B8E10` 三条尾采集器。
--
-- 在 BizHawk 2.11 的 Lua Console 中加载。脚本只读 ROM/WRAM，不写游戏内存；
-- 输出写入仓库内被 .gitignore 排除的 _diag 目录。先由外部创建输出目录：
--   _diag/war_editor
--
-- 不要改 gba_battle_ai_bizhawk_capture.lua 的 OUTPUT_PATH，也不要 F5 清空
-- 已绿的 battlefield jsonl。本脚本只采战争入口编成尾。

-- 路径从本脚本所在的目录算起：BizHawk 执行脚本时以那里为当前目录。
local OUTPUT_PATH = "../_diag/war_editor/war_editor.jsonl"
local CONTROL_PATH = "../_diag/war_editor/joypad_cmd.txt"
local STATUS_PATH = "../_diag/war_editor/capture_status.txt"
local SCREEN_PATH = "../_diag/war_editor/capture_screen.png"
local STATE_DIR = "../_diag/battle_ai/"
local SAVE_DIR = "../_diag/war_editor/"

local PACKET = 0x020220E8
local PACKET_SIZE = 0x48
local RETRY_SCRATCH = 0x020221F8

local HOOKS = {
  [0x080B8E10] = "editor_entry_080b8e10",
  [0x080B8E9A] = "editor_loop_head_080b8e9a",
  [0x080B87DC] = "commander_stage_080b87dc",
  [0x080B8BD4] = "troop_stage_080b8bd4",
  [0x080B8DD8] = "confirm_stage_080b8dd8",
  [0x080B8F40] = "retry_scratch_080b8f40",
  [0x080B8FA8] = "retry_branch_080b8fa8",
  [0x080B910C] = "editor_epilogue_080b910c",
  [0x080B822C] = "subject_080b822c",
  [0x080AF800] = "picker_080af800",
  [0x080AF594] = "picker_index_entry_080af594",
  [0x080AF870] = "picker_index_result_080af870",
  [0x080B8380] = "picker_mapped_080b8380",
  [0x08093F44] = "player_war_editor_call_08093f44",
  [0x08093F48] = "editor_ret_store_08093f48",
  [0x08093F58] = "cancel_skip_apply_08093f58",
  [0x08093F68] = "continue_after_editor_08093f68",
  [0x08093F90] = "resource_init_written_08093f90",
  [0x08093FCE] = "ram_remainder_0801b04c",
  [0x08094032] = "catapult_remainder_0801afc8",
  [0x080940CC] = "gold_chooser_0801ad90",
  [0x08094164] = "food_chooser_0801ae14",
  [0x08093EAC] = "pre_editor_count_080d058c",
  [0x080934EC] = "pre_editor_advice_080934ec",
  [0x08093C00] = "pre_editor_advice_epilogue_08093c00",
  [0x08093EC6] = "pre_editor_advice_result_08093ec6",
  [0x08093ECE] = "pre_editor_advice_abort_08093ece",
  [0x080941D8] = "food_prompt_gate_080934a4",
  [0x08094264] = "sortie_confirm_0801efe4",
  [0x08094268] = "sortie_confirm_result_0801efe4",
  [0x08094270] = "sortie_confirm_no_skip_08094270",
  [0x08093388] = "launch_apply_08093388",
  [0x080942BA] = "player_war_apply_call_080942ba",
}

local function find_bus_domain()
  local domains = memory.getmemorydomainlist()
  for _, name in pairs(domains) do
    if name == "System Bus" then
      return name
    end
  end
  error("BizHawk mGBA 没有返回 System Bus memory domain")
end

local BUS = find_bus_domain()
local out = assert(io.open(OUTPUT_PATH, "a"))
local sequence = 0
local last_hook = "none"
local last_hook_addr = 0
local last_state_cmd = ""
local last_control_text = ""
local pulse_frames_left = 0
local active_control_text = ""
local hold_buttons = false
local solid_buttons = false
local user_frameskip = 0
local user_speed = 400

local function json_escape(value)
  return (tostring(value):gsub("[\\\"%z\1-\31]", function(ch)
    local replacements = {
      ["\\"] = "\\\\",
      ["\""] = "\\\"",
      ["\b"] = "\\b",
      ["\f"] = "\\f",
      ["\n"] = "\\n",
      ["\r"] = "\\r",
      ["\t"] = "\\t",
    }
    return replacements[ch] or string.format("\\u%04x", string.byte(ch))
  end))
end

local function is_array(value)
  local count = 0
  for key, _ in pairs(value) do
    if type(key) ~= "number" or key < 1 or key % 1 ~= 0 then
      return false, 0
    end
    count = count + 1
  end
  for index = 1, count do
    if value[index] == nil then
      return false, 0
    end
  end
  return true, count
end

local function json_encode(value)
  local kind = type(value)
  if kind == "string" then
    return "\"" .. json_escape(value) .. "\""
  elseif kind == "number" then
    return tostring(value)
  elseif kind == "boolean" then
    return value and "true" or "false"
  elseif kind == "nil" then
    return "null"
  elseif kind ~= "table" then
    error("不能编码 JSON 类型: " .. kind)
  end
  local array, count = is_array(value)
  local pieces = {}
  if array then
    for index = 1, count do
      pieces[#pieces + 1] = json_encode(value[index])
    end
    return "[" .. table.concat(pieces, ",") .. "]"
  end
  local keys = {}
  for key, _ in pairs(value) do
    keys[#keys + 1] = tostring(key)
  end
  table.sort(keys)
  for _, key in ipairs(keys) do
    pieces[#pieces + 1] = json_encode(key) .. ":" .. json_encode(value[key])
  end
  return "{" .. table.concat(pieces, ",") .. "}"
end

local function registers()
  return emu.getregisters()
end

local function reg(regs, name)
  return regs[name] or regs[string.lower(name)] or regs[string.upper(name)] or 0
end

local function u8(address)
  return memory.read_u8(address, BUS)
end

local function u16(address)
  return memory.read_u16_le(address, BUS)
end

local function region_hex(address, size)
  local pieces = {}
  for index = 0, size - 1 do
    pieces[#pieces + 1] = string.format("%02x", u8(address + index))
  end
  return table.concat(pieces)
end

local function u16_list_until_ffff(address, cap)
  local entries = {}
  if address == nil or address == 0 then
    return entries
  end
  cap = cap or 6
  for index = 0, cap - 1 do
    local value = u16(address + index * 2)
    entries[#entries + 1] = value
    if value == 0xFFFF then
      break
    end
  end
  return entries
end

local function emit(row)
  sequence = sequence + 1
  row.sequence = sequence
  row.frame = emu.framecount()
  out:write(json_encode(row), "\n")
  out:flush()
end

local function packet_snapshot()
  return {
    packet_020220e8_hex = region_hex(PACKET, PACKET_SIZE),
    flags = u8(PACKET),
    source_city = u8(PACKET + 0x01),
    mode_selector = u8(PACKET + 0x02),
    scratch_020221f8 = u16(RETRY_SCRATCH),
  }
end

emit({
  kind = "header",
  schema = "rotk4_gba_war_editor_trace",
  source = "BizHawk Lua on_bus_exec",
  bizhawk_version = client.getversion(),
  lua_engine = client.get_lua_engine(),
  game_name = gameinfo.getromname(),
  game_hash = gameinfo.getromhash(),
  game_version = "SANGOKUSHI ASXJ/C8 v0",
  system_id = emu.getsystemid(),
  bus_domain = BUS,
})

for address, label in pairs(HOOKS) do
  local hook_address = address
  local hook_label = label
  event.on_bus_exec(function()
    local regs = registers()
    local row = {
      kind = "tail",
      address = string.format("0x%08X", hook_address),
      label = hook_label,
      r0 = reg(regs, "R0"),
      r1 = reg(regs, "R1"),
      r2 = reg(regs, "R2"),
      r3 = reg(regs, "R3"),
      lr = reg(regs, "R14"),
      packet = packet_snapshot(),
    }
    if hook_address == 0x08093F90 then
      local frame = reg(regs, "R7")
      row.resource_init = {
        remaining_catapult = u16(frame + 0x0C),
        remaining_ram = u16(frame + 0x0E),
        carried_gold = u16(frame + 0x10),
        carried_food = u16(frame + 0x12),
      }
    elseif hook_address == 0x080940CC or hook_address == 0x08094164
        or hook_address == 0x08093FCE or hook_address == 0x08094032 then
      row.chooser = {
        current = reg(regs, "R0"),
        max_value = reg(regs, "R1"),
      }
    elseif hook_address == 0x080941D8 then
      row.food_prompt = {
        carried_food = reg(regs, "R0"),
        halfword_02010bd6 = u16(0x02010BD6),
      }
    elseif hook_address == 0x08093EAC then
      row.selector_count = {
        mask = reg(regs, "R0"),
        city = reg(regs, "R1"),
      }
    elseif hook_address == 0x080934EC then
      row.advice_args = {
        r0 = reg(regs, "R0"),
        r1 = reg(regs, "R1"),
        r2 = reg(regs, "R2"),
      }
    elseif hook_address == 0x08093C00 or hook_address == 0x08093EC6 then
      row.advice_result = {
        r0 = reg(regs, "R0"),
        halfword_02010bd6 = u16(0x02010BD6),
      }
    elseif hook_address == 0x08093ECE then
      row.advice_abort = {
        r0 = reg(regs, "R0"),
      }
    elseif hook_address == 0x080AF800 then
      row.picker = {
        list = reg(regs, "R0"),
        r1 = reg(regs, "R1"),
        r2 = reg(regs, "R2"),
        r3 = reg(regs, "R3"),
        list_u16 = u16_list_until_ffff(reg(regs, "R0"), 6),
      }
    elseif hook_address == 0x080AF870 then
      row.picker_index = {
        r0 = reg(regs, "R0"),
      }
    elseif hook_address == 0x080B8380 then
      row.picker_mapped = {
        r0 = reg(regs, "R0"),
      }
    end
    last_hook = hook_label
    last_hook_addr = hook_address
    emit(row)
  end, hook_address, "rotk4_war_editor_" .. hook_label, BUS)
end

event.on_bus_write(function()
  local regs = registers()
  emit({
    kind = "wram_write",
    address = "0x02010BD6",
    label = "halfword_02010bd6_write",
    r0 = reg(regs, "R0"),
    r1 = reg(regs, "R1"),
    r2 = reg(regs, "R2"),
    r3 = reg(regs, "R3"),
    lr = reg(regs, "R14"),
    pc = reg(regs, "R15"),
    value_u16 = u16(0x02010BD6),
    strh_r1 = reg(regs, "R1"),
  })
end, 0x02010BD6, "rotk4_war_editor_02010bd6", BUS)

event.onexit(function()
  out:flush()
  out:close()
end)

local function set_pad(buttons)
  local prefixed = {}
  for name, pressed in pairs(buttons) do
    prefixed[name] = pressed
    prefixed["P1 " .. name] = pressed
  end
  pcall(joypad.set, prefixed)
  pcall(joypad.set, prefixed, 1)
  pcall(joypad.set, buttons)
  pcall(joypad.set, buttons, 1)
end

local function parse_buttons(text)
  local buttons = {
    Up = false,
    Down = false,
    Left = false,
    Right = false,
    Start = false,
    Select = false,
    A = false,
    B = false,
    L = false,
    R = false,
  }
  for token in string.gmatch(string.lower(text or ""), "[a-z]+") do
    if token == "up" then
      buttons.Up = true
    elseif token == "down" then
      buttons.Down = true
    elseif token == "left" then
      buttons.Left = true
    elseif token == "right" then
      buttons.Right = true
    elseif token == "start" then
      buttons.Start = true
    elseif token == "select" then
      buttons.Select = true
    elseif token == "a" then
      buttons.A = true
    elseif token == "b" then
      buttons.B = true
    elseif token == "l" then
      buttons.L = true
    elseif token == "r" then
      buttons.R = true
    end
  end
  return buttons
end

local function apply_one_command(text)
  local path = string.match(text, "^savefile%s+(.+)%s*$")
  if path ~= nil then
    if not string.find(path, "[/\\]") then
      path = SAVE_DIR .. path
    end
    local ok, err = pcall(savestate.save, path)
    last_state_cmd = ok and ("saved " .. path) or ("savefile fail " .. tostring(err))
    return true
  end
  path = string.match(text, "^loadfile%s+(.+)%s*$")
  if path ~= nil then
    if not string.find(path, "[/\\]") then
      path = STATE_DIR .. path
    end
    local ok, err = pcall(savestate.load, path)
    last_state_cmd = ok and ("loaded " .. path) or ("loadfile fail " .. tostring(err))
    return true
  end
  local skip = string.match(text, "^frameskip%s+(%d+)%s*$")
  if skip ~= nil then
    user_frameskip = tonumber(skip)
    client.frameskip(user_frameskip)
    last_state_cmd = "frameskip " .. skip
    return true
  end
  local spd = string.match(text, "^speed%s+(%d+)%s*$")
  if spd ~= nil then
    user_speed = tonumber(spd)
    client.speedmode(user_speed)
    last_state_cmd = "speed " .. spd
    return true
  end
  if text == "shot" then
    pcall(client.screenshot, SCREEN_PATH)
    last_state_cmd = "shot"
    return true
  end
  return false
end

local function apply_state_command(text)
  local handled = false
  for line in string.gmatch(text .. "\n", "([^\r\n]*)\r?\n") do
    if line ~= "" and apply_one_command(line) then
      handled = true
    end
  end
  return handled
end

local function apply_control()
  local handle = io.open(CONTROL_PATH, "r")
  local text = ""
  if handle ~= nil then
    text = handle:read("*a") or ""
    handle:close()
  end
  if text ~= last_control_text then
    last_control_text = text
    if apply_state_command(text) then
      hold_buttons = false
      solid_buttons = false
      active_control_text = ""
      pulse_frames_left = 0
      set_pad(parse_buttons(""))
      return
    end
    local pulse_n, pulse_rest = string.match(text, "^pulse%s+(%d+)%s+(.+)$")
    local hold_requested = string.match(text, "^hold%s+") ~= nil
    local solid_requested = string.match(text, "^solid%s+") ~= nil
    local button_text = text
    local pulse_len = 20
    if pulse_n ~= nil then
      button_text = pulse_rest
      pulse_len = tonumber(pulse_n)
    elseif hold_requested then
      button_text = string.gsub(text, "^hold%s+", "", 1)
    elseif solid_requested then
      button_text = string.gsub(text, "^solid%s+", "", 1)
    end
    hold_buttons = hold_requested
    solid_buttons = solid_requested
    if string.match(button_text, "%S") then
      active_control_text = button_text
      pulse_frames_left = pulse_len
    else
      active_control_text = ""
      pulse_frames_left = 0
      hold_buttons = false
      solid_buttons = false
      set_pad(parse_buttons(""))
      return
    end
  end
  if solid_buttons then
    set_pad(parse_buttons(active_control_text))
    return
  end
  if hold_buttons then
    local fc = emu.framecount()
    if (fc % 10) < 3 then
      set_pad(parse_buttons(active_control_text))
    else
      set_pad(parse_buttons(""))
    end
    return
  end
  if pulse_frames_left > 0 then
    set_pad(parse_buttons(active_control_text))
    pulse_frames_left = pulse_frames_left - 1
    if pulse_frames_left == 0 then
      set_pad(parse_buttons(""))
    end
  end
end

local function write_status()
  local regs = registers()
  local handle = io.open(STATUS_PATH, "w")
  if handle == nil then
    return
  end
  handle:write(string.format(
    "frame=%d pc=0x%08X last_hook=%s last_hook_addr=0x%08X flags=0x%02X scratch=0x%04X city_byte=%d seq=%d\n",
    emu.framecount(),
    reg(regs, "R15") % 0x100000000,
    last_hook,
    last_hook_addr % 0x100000000,
    u8(PACKET),
    u16(RETRY_SCRATCH),
    u8(0x020101B8),
    sequence
  ))
  handle:write("control=" .. json_escape(last_control_text):gsub("\n", " ") .. "\n")
  handle:write("state_cmd=" .. json_escape(last_state_cmd) .. "\n")
  handle:write(string.format("hw_02010bd6=0x%04X output=%s\n", u16(0x02010BD6), OUTPUT_PATH))
  handle:close()
end

console.log("GBA 三国志 IV 战前编成 editor 采集已启动: " .. OUTPUT_PATH)
console.log("ROM hash: " .. gameinfo.getromhash())
console.log("System Bus scope: " .. BUS)

local last_status_frame = -1
local last_screen_frame = -1
client.speedmode(user_speed)
client.frameskip(user_frameskip)
while true do
  apply_control()
  local frame = emu.framecount()
  if frame ~= last_status_frame and frame % 15 == 0 then
    write_status()
    last_status_frame = frame
  end
  if frame ~= last_screen_frame and frame % 30 == 0 then
    pcall(client.screenshot, SCREEN_PATH)
    last_screen_frame = frame
  end
  emu.frameadvance()
end
