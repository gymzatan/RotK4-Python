-- GBA《三国志 IV》战场 COM 原版连续轨迹采集器。
--
-- 在 BizHawk 2.11 的 Lua Console 中加载。脚本只读 ROM/WRAM，不写游戏内存；
-- 输出写入仓库内被 .gitignore 排除的 _diag 目录。先由外部创建输出目录：
--   _diag/battle_ai
--
-- 采集目标不是动画帧，而是可与 Python runtime 对照的 gameplay 地址序列、
-- RNG 参数/返回/seed 和关键 WRAM 区域 hash。

-- 路径从本脚本所在的目录算起：BizHawk 执行脚本时以那里为当前目录。
local OUTPUT_PATH = "../_diag/battle_ai/a4_fill7.jsonl"
local CONTROL_PATH = "../_diag/battle_ai/joypad_cmd.txt"
local STATUS_PATH = "../_diag/battle_ai/capture_status.txt"
local SCREEN_PATH = "../_diag/battle_ai/capture_screen.png"
local CITY_DUMP_PATH = "../_diag/battle_ai/city_troops.txt"
local STATE_DIR = "../_diag/battle_ai/"

local CURRENT_CITY_WORK = 0x0200F3EC
local CURRENT_BATTLE_WORK = 0x0200F450
local RNG_SEED = 0x020111BC
local SELECTED_OFFICER = 0x0200FA3C
local ROOT_TARGET = 0x0200EFBE
local PRIMARY_OFFICER = 0x0200EFBC
local ROUTE_BEGIN = 0x0200F03C
local ROUTE_SIZE = 0x03B0
local RUNTIME_A_BEGIN = 0x02011528
local RUNTIME_A_SIZE = 0x44C0
local RUNTIME_B_BEGIN = 0x020159AC
local RUNTIME_B_SIZE = 0x2C00
local OFFICER_RUNTIME_A_TABLE = 0x02013A88
local OFFICER_RUNTIME_A_TABLE_SIZE = 400 * 0x14
local OFFICER_RUNTIME_B_TABLE = 0x020159C8
local OFFICER_RUNTIME_B_TABLE_SIZE = 400 * 0x1C
local GLOBAL_WORK = 0x02013500
local GLOBAL_WORK_SIZE = 0x0588
local SCENARIO_HEADER = 0x0201345C
local SCENARIO_HEADER_SIZE = 0x00A4
local CITY_RUNTIME_TABLE = 0x02018588
local CITY_RUNTIME_TABLE_SIZE = 43 * 0x5C
local FORCE_RUNTIME_TABLE = 0x020194FC
local FORCE_RUNTIME_TABLE_SIZE = 25 * 0x38
local TERRAIN_LOW = 0x0200F648
local TERRAIN_HIGH = 0x0200F884
local TERRAIN_RAW = 0x0200F960
local TERRAIN_LAYER_SIZE = 20 * 11
local TURN_WORK = 0x0200F724
local TURN_WORK_SIZE = 8
local DIRECTION_ATLAS = 0x0200EFD0
local DIRECTION_ATLAS_SIZE = 42
local BATTLE_INIT_WORK = 0x020221FC
local BATTLE_INIT_WORK_SIZE = 0x0280
local BATTLE_OVERLAY_GRID = 0x02039BC0
local BATTLE_OVERLAY_GRID_SIZE = 0x0DC0

local ACTION_POINTS = {
  [0x0804D1D4] = "scene_outer_0804d1d4",
  [0x0804CD3C] = "turn_order_0804cd3c",
  [0x0804C818] = "per_step_gate_0804c818",
  [0x08023780] = "mode_auto_runner_08023780",
  [0x08023354] = "selected_auto_step_08023354",
  [0x08022FA8] = "ai_root_08022fa8",
  [0x08022B60] = "precheck_self_preservation_08022b60",
  [0x08022E78] = "precheck_fire_clear_08022e78",
  [0x08022EE4] = "precheck_relocation_08022ee4",
  [0x08026BA0] = "enemy_side_root_08026ba0",
  [0x08026EC4] = "friend_side_root_08026ec4",
  [0x080254C4] = "move_family_0_080254c4",
  [0x080255E8] = "move_family_1_080255e8",
  [0x08025738] = "move_family_2_08025738",
  [0x0802583C] = "move_family_3_0802583c",
  [0x08025968] = "move_family_4_08025968",
  [0x08025BC0] = "contact_move_08025bc0",
  [0x08025F30] = "escape_move_08025f30",
  [0x080260CC] = "relocation_080260cc",
  [0x08030F44] = "auto_move_apply_08030f44",
  [0x08026944] = "shared_attack_08026944",
  [0x080267EC] = "auto_charge_080267ec",
  [0x08026A84] = "auto_duel_08026a84",
  [0x0802484C] = "ranged_picker_0802484c",
  [0x08024898] = "catapult_picker_08024898",
  [0x080266E8] = "ranged_wrapper_080266e8",
  [0x08026638] = "catapult_wrapper_08026638",
  [0x08024EC8] = "fire_picker_08024ec8",
  [0x08027960] = "trick_root_08027960",
  [0x0802646C] = "retreat_picker_0802646c",
  [0x08057008] = "immediate_retreat_apply_08057008",
  [0x08058E88] = "retreat_dispatch_08058e88",
  [0x0805815C] = "retreat_unit_apply_0805815c",
  [0x08027B3C] = "wait_tail_08027b3c",
  [0x0805C194] = "action_end_0805c194",
  [0x0804AE20] = "result_conversion_0804ae20",
  [0x0804A894] = "stage_transition_0804a894",
  [0x080506E4] = "decisive_continuation_080506e4",
  [0x08050424] = "decisive_accepted_08050424",
  [0x0804FBF4] = "decisive_bracket_0804fbf4",
  [0x0804CE8C] = "opposite_side_followup_0804ce8c",
  [0x0804CEB4] = "result_presenter_0804ceb4",
  [0x0804E354] = "no_result_finalize_0804e354",
  [0x0804D1B4] = "scene_outer_finalize_0804d1b4",
  [0x0802BF6C] = "gate_attack_0802bf6c",
  [0x08026294] = "gate_assault_08026294",
  [0x0802BB14] = "gate_assault_apply_0802bb14",
  [0x0802A8F0] = "fire_arrow_apply_0802a8f0",
  [0x0802A538] = "ranged_apply_0802a538",
  [0x0802B620] = "catapult_apply_0802b620",
  [0x0802C31C] = "fire_arrow_avail_0802c31c",
  [0x0802C560] = "catapult_avail_0802c560",
  [0x08053094] = "confusion_apply_08053094",
  [0x08055B3C] = "chain_apply_08055b3c",
  [0x08056858] = "false_report_apply_08056858",
  [0x08056BE4] = "false_report_handler_08056be4",
  [0x080562D4] = "lightning_apply_080562d4",
  [0x08056340] = "lightning_confirm_08056340",
  [0x080549A0] = "rockfall_apply_080549a0",
  [0x08032A94] = "taunt_wrapper_08032a94",
  [0x08032588] = "taunt_morale_apply_08032588",
  [0x08053610] = "friendly_fire_apply_08053610",
  [0x080251FC] = "false_report_picker_080251fc",
  [0x080250C4] = "confusion_picker_080250c4",
  [0x08025160] = "chain_picker_08025160",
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
local out = assert(io.open(OUTPUT_PATH, "w"))
local sequence = 0
local battle_active = false
local ai_action_active = false
local rng_stack = {}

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

local function u32(address)
  return memory.read_u32_le(address, BUS)
end

local function w8(address, value)
  memory.write_u8(address, value % 256, BUS)
end

local function w16(address, value)
  memory.write_u16_le(address, value % 65536, BUS)
end

local CITY_FIELD_OFF = {
  gold = {0x12, 2},
  food = {0x14, 2},
  soldiers = {0x16, 2},
  owner = {0x18, 1},
  xbows = {0x22, 2},
  sxbows = {0x24, 2},
  horses = {0x26, 2},
  axbows = {0x28, 2},
  catapults = {0x2A, 1},
  rams = {0x2B, 1},
}

local function city_record(city_id)
  return CITY_RUNTIME_TABLE + city_id * 0x5C
end

local function officer_a(oid)
  return OFFICER_RUNTIME_A_TABLE + (oid - 1) * 0x14
end

local function officer_b(oid)
  return OFFICER_RUNTIME_B_TABLE + (oid - 1) * 0x1C
end

local function emit(row)
  sequence = sequence + 1
  row.sequence = sequence
  row.frame = emu.framecount()
  out:write(json_encode(row), "\n")
  out:flush()
end

local function region_hex(address, size)
  local pieces = {}
  for index = 0, size - 1 do
    pieces[#pieces + 1] = string.format("%02x", u8(address + index))
  end
  return table.concat(pieces)
end

local function replay_snapshot()
  return {
    current_city_work_hex = region_hex(CURRENT_CITY_WORK, 0x0064),
    current_battle_work_hex = region_hex(CURRENT_BATTLE_WORK, 0x01F8),
    route_work_hex = region_hex(ROUTE_BEGIN, ROUTE_SIZE),
    runtime_a_table_hex = region_hex(OFFICER_RUNTIME_A_TABLE, OFFICER_RUNTIME_A_TABLE_SIZE),
    runtime_b_table_hex = region_hex(OFFICER_RUNTIME_B_TABLE, OFFICER_RUNTIME_B_TABLE_SIZE),
    global_work_hex = region_hex(GLOBAL_WORK, GLOBAL_WORK_SIZE),
    scenario_header_hex = region_hex(SCENARIO_HEADER, SCENARIO_HEADER_SIZE),
    city_runtime_table_hex = region_hex(CITY_RUNTIME_TABLE, CITY_RUNTIME_TABLE_SIZE),
    force_runtime_table_hex = region_hex(FORCE_RUNTIME_TABLE, FORCE_RUNTIME_TABLE_SIZE),
    terrain_low_hex = region_hex(TERRAIN_LOW, TERRAIN_LAYER_SIZE),
    terrain_high_hex = region_hex(TERRAIN_HIGH, TERRAIN_LAYER_SIZE),
    terrain_raw_hex = region_hex(TERRAIN_RAW, TERRAIN_LAYER_SIZE),
    turn_work_hex = region_hex(TURN_WORK, TURN_WORK_SIZE),
    direction_atlas_hex = region_hex(DIRECTION_ATLAS, DIRECTION_ATLAS_SIZE),
    battle_init_work_hex = region_hex(BATTLE_INIT_WORK, BATTLE_INIT_WORK_SIZE),
    overlay_grid_hex = region_hex(BATTLE_OVERLAY_GRID, BATTLE_OVERLAY_GRID_SIZE),
  }
end

local function state_snapshot()
  return {
    mode = u8(CURRENT_BATTLE_WORK + 0x02),
    winner = u8(CURRENT_BATTLE_WORK + 0x05),
    result_state = u8(CURRENT_BATTLE_WORK + 0x06),
    city = u8(CURRENT_BATTLE_WORK + 0x07),
    selected = u16(SELECTED_OFFICER),
    primary = u16(PRIMARY_OFFICER),
    root_target = u16(ROOT_TARGET),
    rng_seed = u32(RNG_SEED),
    current_battle_hash = memory.hash_region(CURRENT_BATTLE_WORK, 0x01F8, BUS),
    current_city_hash = memory.hash_region(CURRENT_CITY_WORK, 0x0064, BUS),
    route_hash = memory.hash_region(ROUTE_BEGIN, ROUTE_SIZE, BUS),
    runtime_a_hash = memory.hash_region(RUNTIME_A_BEGIN, RUNTIME_A_SIZE, BUS),
    runtime_b_hash = memory.hash_region(RUNTIME_B_BEGIN, RUNTIME_B_SIZE, BUS),
  }
end

emit({
  kind = "header",
  schema = "rotk4_gba_battle_ai_trace",
  source = "BizHawk Lua on_bus_exec",
  bizhawk_version = client.getversion(),
  lua_engine = client.get_lua_engine(),
  game_name = gameinfo.getromname(),
  game_hash = gameinfo.getromhash(),
  game_version = "SANGOKUSHI ASXJ/C8 v0",
  system_id = emu.getsystemid(),
  bus_domain = BUS,
})

for address, label in pairs(ACTION_POINTS) do
  local hook_address = address
  local hook_label = label
  event.on_bus_exec(function()
    if hook_address == 0x0804D1D4 or hook_address == 0x0804CD3C or hook_address == 0x08023780 then
      battle_active = true
    end
    if not battle_active then
      return
    end
    if hook_address == 0x08022FA8 then
      ai_action_active = true
    end
    local regs = registers()
    local row = {
      kind = "action",
      address = string.format("0x%08X", hook_address),
      label = hook_label,
      r0 = reg(regs, "R0"),
      r1 = reg(regs, "R1"),
      r2 = reg(regs, "R2"),
      r3 = reg(regs, "R3"),
      lr = reg(regs, "R14"),
      state = state_snapshot(),
    }
    if hook_address == 0x08022FA8 or hook_address == 0x0805C194
        or (hook_address == 0x0804AE20 and ai_action_active)
        or hook_address == 0x080506E4 or hook_address == 0x0804CE8C
        or hook_address == 0x0804D1B4 or hook_address == 0x0802BF6C
        or hook_address == 0x08026294 or hook_address == 0x0802BB14
        or hook_address == 0x0802A8F0 or hook_address == 0x0802A538
        or hook_address == 0x0802B620
        or hook_address == 0x08053094 or hook_address == 0x08055B3C
        or hook_address == 0x08056858 then
      row.replay = replay_snapshot()
    end
    emit(row)
    if hook_address == 0x0804AE20 and ai_action_active
        and (reg(regs, "R14") % 0x100000000) == 0x08023567 then
      ai_action_active = false
    end
  end, hook_address, "rotk4_" .. hook_label, BUS)
end

event.on_bus_exec(function()
  if not battle_active or not ai_action_active then
    return
  end
  local regs = registers()
  rng_stack[#rng_stack + 1] = {
    upper = reg(regs, "R0") % 0x10000,
    seed_before = u32(RNG_SEED),
    caller_lr = reg(regs, "R14"),
    frame = emu.framecount(),
  }
end, 0x08071500, "rotk4_rng_entry_08071500", BUS)

event.on_bus_exec(function()
  if not battle_active or not ai_action_active then
    return
  end
  local pending = rng_stack[#rng_stack]
  if pending == nil then
    error("0x0807153A 没有对应的 0x08071500 entry")
  end
  rng_stack[#rng_stack] = nil
  local regs = registers()
  emit({
    kind = "rng",
    address = "0x08071500",
    return_address = "0x0807153A",
    upper = pending.upper,
    value = reg(regs, "R0") % 0x10000,
    seed_before = pending.seed_before,
    seed_after = u32(RNG_SEED),
    caller_lr = pending.caller_lr,
    entry_frame = pending.frame,
  })
end, 0x0807153A, "rotk4_rng_return_0807153a", BUS)

event.onexit(function()
  emit({kind = "footer", pending_rng_depth = #rng_stack})
  out:close()
end, "rotk4_battle_ai_capture_close")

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

local last_control_text = ""
local pulse_frames_left = 0
local active_control_text = ""
local hold_buttons = false
local solid_buttons = false
local last_state_cmd = ""
local user_frameskip = 8
local user_speed = 400
local was_busy = false

local function hover_city_id()
  local cx = u16(0x020110FA)
  local cy = u16(0x020110FC)
  local best = 255
  local best_d = 0x7FFFFFFF
  for id = 0, 42 do
    local raw_x = u16(0x081F6EE4 + id * 4)
    local raw_y = u16(0x081F6EE4 + id * 4 + 2)
    local x = (raw_x - 0x10) % 65536
    local y = (raw_y + 0x18) % 65536
    local dx = cx - x
    local dy = cy - y
    if dx >= 32768 then
      dx = dx - 65536
    end
    if dy >= 32768 then
      dy = dy - 65536
    end
    local d = dx * dx + dy * dy
    if d < best_d then
      best_d = d
      best = id
    end
  end
  return best, cx, cy, best_d
end

local function apply_one_command(text)
  local slot = string.match(text, "^save%s+(%d+)%s*$")
  if slot ~= nil then
    local ok, err = pcall(savestate.saveslot, tonumber(slot))
    last_state_cmd = ok and ("saved slot " .. slot) or ("save slot fail " .. tostring(err))
    return true
  end
  slot = string.match(text, "^load%s+(%d+)%s*$")
  if slot ~= nil then
    local ok, err = pcall(savestate.loadslot, tonumber(slot))
    last_state_cmd = ok and ("loaded slot " .. slot) or ("load slot fail " .. tostring(err))
    battle_active = false
    ai_action_active = false
    rng_stack = {}
    return true
  end
  local path = string.match(text, "^savefile%s+(.+)%s*$")
  if path ~= nil then
    if not string.find(path, "[/\\]") then
      path = STATE_DIR .. path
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
    battle_active = false
    ai_action_active = false
    rng_stack = {}
    return true
  end
  path = string.match(text, "^reopen%s+(.+)%s*$")
  if path ~= nil then
    if not string.find(path, "[/\\]") then
      path = STATE_DIR .. path
    end
    out:flush()
    out:close()
    OUTPUT_PATH = path
    out = assert(io.open(OUTPUT_PATH, "w"))
    sequence = 0
    battle_active = false
    ai_action_active = false
    rng_stack = {}
    emit({
      kind = "header",
      schema = "rotk4_gba_battle_ai_trace",
      source = "BizHawk Lua on_bus_exec",
      bizhawk_version = client.getversion(),
      lua_engine = client.get_lua_engine(),
      game_name = gameinfo.getromname(),
      game_hash = gameinfo.getromhash(),
      game_version = "SANGOKUSHI ASXJ/C8 v0",
      system_id = emu.getsystemid(),
      bus_domain = BUS,
      output_path = OUTPUT_PATH,
    })
    last_state_cmd = "reopened " .. path
    return true
  end
  local poke8_addr, poke8_val = string.match(text, "^poke8%s+(0x[%x]+)%s+(0x[%x]+)%s*$")
  if poke8_addr == nil then
    poke8_addr, poke8_val = string.match(text, "^poke8%s+(0x[%x]+)%s+(%d+)%s*$")
  end
  if poke8_addr ~= nil then
    local addr = tonumber(poke8_addr)
    local value = tonumber(poke8_val)
    local ok, err = pcall(w8, addr, value)
    last_state_cmd = ok and string.format("poke8 0x%08X=%d", addr, value) or ("poke8 fail " .. tostring(err))
    return true
  end
  local poke16_addr, poke16_val = string.match(text, "^poke16%s+(0x[%x]+)%s+(0x[%x]+)%s*$")
  if poke16_addr == nil then
    poke16_addr, poke16_val = string.match(text, "^poke16%s+(0x[%x]+)%s+(%d+)%s*$")
  end
  if poke16_addr ~= nil then
    local addr = tonumber(poke16_addr)
    local value = tonumber(poke16_val)
    local ok, err = pcall(w16, addr, value)
    last_state_cmd = ok and string.format("poke16 0x%08X=%d", addr, value) or ("poke16 fail " .. tostring(err))
    return true
  end
  local city_id, field, field_val = string.match(text, "^pokecity%s+(%d+)%s+([%a]+)%s+(%d+)%s*$")
  if city_id ~= nil then
    local cid = tonumber(city_id)
    local spec = CITY_FIELD_OFF[field]
    if spec == nil or cid > 42 then
      last_state_cmd = "pokecity fail unknown field/city " .. text
      return true
    end
    local rec = city_record(cid)
    local ok, err
    if spec[2] == 1 then
      ok, err = pcall(w8, rec + spec[1], tonumber(field_val))
    else
      ok, err = pcall(w16, rec + spec[1], tonumber(field_val))
    end
    last_state_cmd = ok and ("pokecity " .. cid .. " " .. field .. "=" .. field_val) or ("pokecity fail " .. tostring(err))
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
      joypad.set(parse_buttons(""), 1)
      set_pad(parse_buttons(""))
      return
    end
    local skip = string.match(text, "^frameskip%s+(%d+)%s*$")
    if skip ~= nil then
      user_frameskip = tonumber(skip)
      client.frameskip(user_frameskip)
      last_state_cmd = "frameskip " .. skip
      hold_buttons = false
      solid_buttons = false
      active_control_text = ""
      pulse_frames_left = 0
      return
    end
    local spd = string.match(text, "^speed%s+(%d+)%s*$")
    if spd ~= nil then
      user_speed = tonumber(spd)
      client.speedmode(user_speed)
      last_state_cmd = "speed " .. spd
      hold_buttons = false
      solid_buttons = false
      active_control_text = ""
      pulse_frames_left = 0
      return
    end
    if text == "shot" then
      pcall(client.screenshot, SCREEN_PATH)
      last_state_cmd = "shot"
      hold_buttons = false
      solid_buttons = false
      active_control_text = ""
      pulse_frames_left = 0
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
      joypad.set(parse_buttons(""), 1)
      set_pad(parse_buttons(""))
      return
    end
  end
  if solid_buttons then
    set_pad(parse_buttons(active_control_text))
    return
  end
  if hold_buttons then
    -- KOEI latches on press edges; a solid hold will not dismiss map reports.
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
      joypad.set(parse_buttons(""), 1)
    end
    return
  end
  -- Do not joypad.set empty every frame: that stomps keyboard overlays.
end

local function write_status()
  local regs = registers()
  local handle = io.open(STATUS_PATH, "w")
  if handle == nil then
    return
  end
  local pad = joypad.get()
  local pad_a = "nil"
  local pad_r = "nil"
  local pad_l = "nil"
  local pad_select = "nil"
  if type(pad) == "table" then
    pad_a = tostring(pad.A or pad["P1 A"])
    pad_r = tostring(pad.R or pad["P1 R"])
    pad_l = tostring(pad.L or pad["P1 L"])
    pad_select = tostring(pad.Select or pad["P1 Select"])
  end
  handle:write(string.format(
    "frame=%d battle_active=%s ai_action_active=%s pc=0x%08X scenario=%d selected=%d city=%d mode=%d seed=%u city_byte=%d weather=%d work10=%d map_class=%d gate=%d\n",
    emu.framecount(),
    tostring(battle_active),
    tostring(ai_action_active),
    reg(regs, "R15") % 0x100000000,
    u8(GLOBAL_WORK + 5),
    u16(SELECTED_OFFICER),
    u8(CURRENT_BATTLE_WORK + 7),
    u8(CURRENT_BATTLE_WORK + 2),
    u32(RNG_SEED),
    u8(0x020101B8),
    u8(CURRENT_CITY_WORK + 0x0D),
    u8(CURRENT_CITY_WORK + 0x10),
    u8(CURRENT_CITY_WORK + 0x0C),
    u8(CURRENT_CITY_WORK + 0x11)
  ))
    handle:write(string.format(
    "control=%s pulse_left=%d pad_A=%s pad_L=%s pad_R=%s pad_Select=%s keyinput=0x%04X\n",
    json_escape(last_control_text):gsub("\n", " "),
    pulse_frames_left,
    pad_a,
    pad_l,
    pad_r,
    pad_select,
    u16(0x04000130)
  ))
  handle:write("state_cmd=" .. json_escape(last_state_cmd) .. "\n")
  handle:write(string.format("tracker2261C=%u ea94_0=%d ea94_1=%d target247=%d\n", u32(0x0202261C), u8(0x0200EA94), u8(0x0200EA94 + 1), u8(0x0201C247)))
  local hover, hx, hy, hd = hover_city_id()
  handle:write(string.format("hover_city=%d map_x=%d map_y=%d hover_d=%d\n", hover, hx, hy, hd))
  local city_byte = u8(0x020101B8)
  if city_byte < 43 then
    local rec = CITY_RUNTIME_TABLE + city_byte * 0x5C
    handle:write(string.format(
      "view_city=%d gold=%d food=%d soldiers_100=%d owner=%d xbows=%d horses=%d catapults=%d rams=%d\n",
      city_byte,
      u16(rec + 0x12),
      u16(rec + 0x14),
      u16(rec + 0x16),
      u8(rec + 0x18),
      u16(rec + 0x22),
      u16(rec + 0x26),
      u8(rec + 0x2A),
      u8(rec + 0x2B)
    ))
  end
  local names = {}
  if type(pad) == "table" then
    for key, _ in pairs(pad) do
      names[#names + 1] = tostring(key)
    end
    table.sort(names)
    handle:write("joypad_keys=" .. table.concat(names, ",") .. "\n")
  end
  local cursor = 0x020223D8
  handle:write(string.format(
    "cursor_obj active=%d vx=%d vy=%d e24=%d e26=%d\n",
    u16(cursor + 0x18),
    u16(cursor + 0x1A),
    u16(cursor + 0x1E),
    u16(cursor + 0x24),
    u16(cursor + 0x26)
  ))
  local occ_bits = {}
  for y = 0, 10 do
    for x = 0, 19 do
      local occ = u16(0x0200F466 + (y * 20 + x) * 2)
      if occ ~= 0 and occ ~= 0xFFFF then
        occ_bits[#occ_bits + 1] = string.format("%d,%d:%d", x, y, occ)
      end
    end
  end
  handle:write("occupancy=" .. table.concat(occ_bits, " ") .. "\n")
  local raw_row = {}
  for y = 0, 10 do
    local cells = {}
    for x = 0, 19 do
      cells[#cells + 1] = string.format("%02X", u8(TERRAIN_RAW + y * 20 + x))
    end
    raw_row[#raw_row + 1] = string.format("raw%02d %s", y, table.concat(cells, " "))
  end
  handle:write(table.concat(raw_row, "\n") .. "\n")
  local oids = {154, 163, 189, 203, 112, 119}
  local obits = {}
  for _, oid in ipairs(oids) do
    local b = officer_b(oid)
    obits[#obits + 1] = string.format(
      "%d@%d,%d f1a=0x%04X s=%d b18=%d",
      oid,
      u8(b + 0x0A),
      u8(b + 0x0B),
      u16(b + 0x1A),
      u16(b + 0x12),
      u8(b + 0x18)
    )
  end
  handle:write("officers " .. table.concat(obits, " | ") .. "\n")
  local b18_bits = {}
  for oid = 1, 400 do
    local val = u8(officer_b(oid) + 0x18)
    if val ~= 0 then
      b18_bits[#b18_bits + 1] = string.format("%d:%d", oid, val)
    end
  end
  handle:write("b18_nonzero " .. table.concat(b18_bits, " ") .. "\n")
  local slots = {}
  for slot = 0, 21 do
    local e = BATTLE_INIT_WORK + 0x10 + slot * 0x10
    local oid = u16(e + 0x08)
    local active = u16(e + 0x0A)
    if oid ~= 0 and oid ~= 0xFFFF then
      slots[#slots + 1] = string.format(
        "%d:oid=%d act=%d packed=0x%04X proc=%d",
        slot, oid, active, u16(e + 0x02), u16(e + 0x0C)
      )
    end
  end
  handle:write("init_slots " .. table.concat(slots, " ") .. "\n")
  handle:close()
  local dump = io.open(CITY_DUMP_PATH, "w")
  if dump ~= nil then
    dump:write("id owner gold food soldiers_100 xbows sxbows horses catapults rams officers_head\n")
    for city_id = 0, 42 do
      local rec = CITY_RUNTIME_TABLE + city_id * 0x5C
      local soldiers = u16(rec + 0x16)
      local owner = u8(rec + 0x18)
      if soldiers > 0 or owner ~= 0xFF then
        dump:write(string.format(
          "%d %d %d %d %d %d %d %d %d %d %d\n",
          city_id,
          owner,
          u16(rec + 0x12),
          u16(rec + 0x14),
          soldiers,
          u16(rec + 0x22),
          u16(rec + 0x24),
          u16(rec + 0x26),
          u8(rec + 0x2A),
          u8(rec + 0x2B),
          u16(rec + 0x02)
        ))
      end
    end
    dump:close()
  end
  local officers = io.open(STATE_DIR .. "city_officers.txt", "w")
  if officers ~= nil then
    officers:write("oid city owner loyalty cap12 profile next b12 flags1a b18\n")
    for city_id = 0, 42 do
      local oid = u16(city_record(city_id) + 0x02)
      local seen = 0
      while oid ~= 0 and oid ~= 0xFFFF and oid <= 400 and seen < 20 do
        local a = officer_a(oid)
        local b = officer_b(oid)
        officers:write(string.format(
          "%d %d %d %d 0x%08X %d %d %d 0x%04X %d\n",
          oid,
          u8(a + 0x09),
          u8(a + 0x0A),
          u8(a + 0x08),
          u32(a + 0x0C),
          u16(a + 0x12),
          u16(a + 0x00),
          u16(b + 0x12),
          u16(b + 0x1A),
          u8(b + 0x18)
        ))
        oid = u16(a + 0x00)
        seen = seen + 1
      end
    end
    officers:close()
  end
end

console.log("GBA 三国志 IV 战场 COM 采集已启动: " .. OUTPUT_PATH)
console.log("ROM hash: " .. gameinfo.getromhash())
console.log("System Bus scope: " .. BUS)

local last_status_frame = -1
local last_screen_frame = -1
client.speedmode(user_speed)
client.frameskip(user_frameskip)
while true do
  apply_control()
  local frame = emu.framecount()
  local status_every = 30
  local screen_every = 60
  if battle_active then
    client.frameskip(0)
  else
    client.frameskip(user_frameskip)
  end
  local busy = pulse_frames_left > 0 or solid_buttons or hold_buttons
  if frame ~= last_status_frame and (frame % status_every == 0 or busy or was_busy) then
    write_status()
    last_status_frame = frame
  end
  if frame ~= last_screen_frame and (frame % screen_every == 0 or busy or was_busy) then
    pcall(client.screenshot, SCREEN_PATH)
    last_screen_frame = frame
  end
  was_busy = busy
  emu.frameadvance()
end
