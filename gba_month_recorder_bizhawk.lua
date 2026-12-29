-- GBA《三国志 IV》无玩家长局的逐月记录器，供 long_game_audit.py 使用。
--
-- 用 BizHawk 2.11 从开机运行 ROM，脚本自己按键：标题、剧本、第一位君主、别国战争不看、模式、登录武将不登场、级别。
-- 第一回合 0x0807F504 时把 25 个人类君主标记清零，此后每位君主都由电脑操作。除这一次清零外不写游戏内存。
-- 环境变量：REC_OUT 输出目录（须已存在）、REC_SCENARIO 0..5、REC_LEVEL 0 通常 / 1 上级、REC_MODE 0 史实 / 1 假想、REC_MONTHS 月数。
--
-- months.txt 每行是一次 0x0807F46E：序号 年 月 种子 抽数 帧 七段内存的哈希 其中空转的抽数
-- idle.txt 每行是一次按 CPU 速度读键的循环结束：T 地点 规则抽数 种子 空转抽数
-- play.txt：setup 种子（0x0808937C 开始时，假想模式在其中抽数）；title 种子（第一次 0x08062EA0）；asked 种子（第一回合前的提问 0x080B00D8 答“是”以后）；turn 年 月 种子 七段哈希；end 月数 年 月 规则抽数 种子 七段哈希
-- 之后用 gba_build_long_game_months.py 写成 rom_free_csv_runtime/long_game_months.csv。

local BASE = os.getenv("REC_OUT")
local SCENARIO, LEVEL = tonumber(os.getenv("REC_SCENARIO") or 0), tonumber(os.getenv("REC_LEVEL") or 0)
local MODE, MONTHS = tonumber(os.getenv("REC_MODE") or 0), tonumber(os.getenv("REC_MONTHS") or 24)
local BUS = "System Bus"
local SEED = 0x020111BC
local SECTIONS = {
  { 0x0201345C, 0xA4 }, { 0x02018588, 0xF74 }, { 0x020194FC, 0x578 }, { 0x02013A88, 0x1F40 }, { 0x020159C8, 0x2BC0 }, { 0x02013500, 0x588 }, { 0x0201A9A4, 0x10CC },
}
-- 这些循环看时钟 0x08001970 或曲子 0x080B60B8，不等帧就再读键，每次读键抽一个数。
local LOOPS = {
  { 0x0801F344, 0x0801F386 }, { 0x0802ECD4, 0x0802EE0E }, { 0x08034C1C, 0x08034CF0 }, { 0x08065A40, 0x08065A9C },
  { 0x080786EC, 0x08078778 }, { 0x080810E0, 0x080811B2 }, { 0x0808B980, 0x0808BA3A },
}

local play, book, spare = io.open(BASE .. "/play.txt", "w"), io.open(BASE .. "/months.txt", "w"), io.open(BASE .. "/idle.txt", "w")
local titled, started, over = false, false, false
local months, draws, idle, pending, last, asking = 0, 0, 0, nil, 0, nil

local function say(text) play:write(text .. "\n"); play:flush() end
local function seed() return memory.read_u32_le(SEED, BUS) end
local function date() return memory.read_u16_le(0x0201345C, BUS), memory.read_u8(0x0201345E, BUS) end

local function hashes()
  local out = {}
  for _, one in ipairs(SECTIONS) do out[#out + 1] = string.sub(memory.hash_region(one[1] - 0x02000000, one[2], "EWRAM"), 1, 12) end
  return table.concat(out, " ")
end

local function press(keys, held, after)
  for _ = 1, held do joypad.set(keys); emu.frameadvance() end
  for _ = 1, after do emu.frameadvance() end
end

local function polling(regs)
  if regs["R14"] % 0x100000000 ~= 0x0807F5FD then return nil end
  local sp, found = regs["R13"] % 0x100000000, 0
  for index = 0, 24 do
    local value = memory.read_u32_le(sp + 4 * index, BUS)
    if value % 2 == 1 and value > 0x08000000 and value < 0x080D1E78 then
      for _, one in ipairs(LOOPS) do if value > one[1] and value < one[2] then return one[1] end end
      found = found + 1
      if found == 4 then return nil end
    end
  end
  return nil
end

local function settle()
  if pending then
    spare:write(string.format("T %08X %d %08X %d\n", pending, draws - idle, seed(), idle)); spare:flush()
    pending = nil
  end
end

event.on_bus_exec(function()
  if not titled then say(string.format("setup %08X", seed())) end
end, 0x0808937C, "setup", BUS)

event.on_bus_exec(function()
  if not titled then titled = true; say(string.format("title %08X", seed())) end
end, 0x08062EA0, "title", BUS)

event.on_bus_exec(function()
  if titled and not started then asking = emu.framecount() end
end, 0x080B00D8, "asking", BUS)

event.on_bus_exec(function()
  if titled and not started then asking = nil; say(string.format("asked %08X", seed())) end
end, 0x080B0104, "asked", BUS)

event.on_bus_exec(function()
  if not started then return end
  local regs = emu.getregisters()
  if regs["R0"] % 0x10000 ~= 0 then
    local site = polling(regs)
    if site then pending = site; idle = idle + 1 else settle() end
    draws = draws + 1
  end
end, 0x08071500, "draw", BUS)

event.on_bus_exec(function()
  if started then return end
  started, last = true, emu.framecount()
  for force = 0, 24 do memory.write_u8(0x0201351D + force, 0, BUS) end
  local year, month = date()
  say(string.format("turn %d %d %08X %s", year, month, seed(), hashes()))
end, 0x0807F504, "turn", BUS)

event.on_bus_exec(function()
  if not started then return end
  settle()
  months, last = months + 1, emu.framecount()
  local year, month = date()
  book:write(string.format("%d %d %d %08X %d %d %s %d\n", months, year, month, seed(), draws, last, hashes(), idle)); book:flush()
end, 0x0807F46E, "month", BUS)

event.on_bus_exec(function()
  if not started or over then return end
  settle()
  over = true
  local year, month = date()
  say(string.format("end %d %d %d %d %08X %s", months, year, month, draws - idle, seed(), hashes()))
end, 0x0807A4E4, "end", BUS)

local ok, why = pcall(function()
  client.speedmode(6400)
  for _ = 1, 300 do emu.frameadvance() end
  press({ Start = true }, 3, 120); press({ Start = true }, 3, 120); press({ A = true }, 3, 120)
  for _ = 1, SCENARIO do press({ Down = true }, 3, 20) end
  press({ A = true }, 3, 120); press({ A = true }, 3, 120); press({ A = true }, 3, 120)
  press({ Up = true }, 3, 20)
  press({ A = true }, 3, 120); press({ A = true }, 3, 120)
  if MODE == 1 then press({ Right = true }, 3, 20) end
  press({ A = true }, 3, 120); press({ A = true }, 3, 120)
  if LEVEL == 1 then press({ Right = true }, 3, 20) end
  press({ A = true }, 3, 120)
  press({ A = true }, 3, 60)
  for _ = 1, 60000 do  -- 第一个月的报文按时自己翻页，按键会缩短它们并改变抽数，所以只在提问时按
    if started then break end
    if asking and emu.framecount() - asking > 40 then press({ A = true }, 3, 57) else emu.frameadvance() end
  end
  while started and not over and months < MONTHS and emu.framecount() - last < 200000 do emu.frameadvance() end
end)
say(string.format("done %s %s", tostring(ok), tostring(why)))
play:close(); book:close(); spare:close()
client.exit()
