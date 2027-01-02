-- Pedal overlay for openOMSI: clutch, brake, throttle, the gear, kneeling and the parking brake.
-- Small, see-through and without words, made for recording videos.
local BARS, RED = 58, 0.9

local cfg = omsi.plugin.settings({
  { key = "opacity", type = "number", label = "Opacity %", default = 75, min = 20, max = 100, step = 5 },
  { key = "size", type = "number", label = "Size %", default = 100, min = 60, max = 250, step = 10 },
  { key = "corner", type = "choice", label = "Corner", choices = { "bottom_left", "bottom_right", "top_left", "top_right" }, default = "bottom_left" },
  { key = "gear", type = "choice", label = "Gear", choices = { "auto", "H", "letter" }, default = "auto" },
}, "Pedal overlay")

local shown, height

-- The same share of the picture on every screen, whatever Windows' own scaling is: 100 % is 174 of 1920.
local function factor()
  return cfg.size / 100 * height / 1080
end

local function alpha(a) return string.format("%02X", math.floor(a * cfg.opacity / 100 * 255 + 0.5)) end

local function bar(kind, value)
  value = math.max(0, math.min(1, value or 0))
  local level = math.floor(value * BARS + 0.5)
  if kind ~= "clutch" and value >= RED then kind = "red" end
  return string.format("img/%s_%02d.png", kind, level)
end

-- omsi.bus.kneeling() knows the Volvos. The Scania Citywide's scripts have variables of their own:
-- kneel_allowed, and the height the body is to stand at, which then drops by 8 cm.
local rest
local function kneeling()
  if omsi.bus.kneeling() then return 1 end
  local allowed, height_wanted = omsi.var("kneel_allowed"), omsi.var("bremse_level_setpoint")
  if not allowed or not height_wanted then return 0 end
  if not rest or height_wanted > rest then rest = height_wanted end
  return allowed == 1 and height_wanted < rest - 0.04 and 1 or 0
end

-- An automatic's selector (0 R, 1 N, above D) and gear. omsi.bus.gear() says 0 while the clutch is open,
-- so a bus standing in D would show N.
local function automatic(gear)
  local selector, engaged = omsi.var("antrieb_getr_gangwahl"), omsi.var("antrieb_getr_gang")
  if engaged and engaged > 0 then gear = engaged end
  if not selector then selector = gear < 0 and 0 or gear == 0 and 1 or 2 end
  if selector < 0.5 then return "R" elseif selector < 1.5 then return "N" end
  return gear > 0 and "D" .. math.floor(gear) or "D"
end

local function state()
  local throttle, brake, clutch = omsi.bus.controls()
  local lever = omsi.var("man_want") -- where the H lever stands, only on the manual buses
  local gear = lever or omsi.bus.gear() or 0
  local manual = cfg.gear == "H" or cfg.gear == "auto" and lever ~= nil
  local name = gear < 0 and "R" or gear == 0 and "N" or tostring(math.floor(gear))
  return {
    clutch = bar("clutch", clutch), brake = bar("brake", brake), throttle = bar("throttle", throttle),
    gate = manual and "img/gate_" .. (gear > 6 and "6" or name) .. ".png" or nil,
    letter = not manual and automatic(gear) or nil,
    state = string.format("img/state_%d%d.png", kneeling(), omsi.bus.handbrake() and 1 or 0),
  }
end

local function letter_color(t)
  local c = t:sub(1, 1)
  return (c == "D" and "#97C459" or c == "R" and "#EF9F27" or "#FFFFFF") .. alpha(1)
end

local function build(s)
  local k, tint = factor(), "#FFFFFF" .. alpha(1)
  local function pic(id, w, h) return { type = "image", id = id, src = s[id], width = w * k, height = h * k, color = tint } end
  local ok, why = omsi.ui.set("pedals", {
    anchor = cfg.corner, x = 14 * k, y = 14 * k, width = (s.gate and 174 or 160) * k, padding = 9 * k, radius = 8 * k,
    background = "#14161A" .. alpha(0.45),
    children = { { type = "row", gap = 12 * k, children = {
      { type = "row", gap = 5 * k, children = { pic("clutch", 8, 58), pic("brake", 8, 58), pic("throttle", 8, 58) } },
      s.gate and pic("gate", 62, 62)
        or { type = "text", id = "letter", text = s.letter, size = 26 * k, weight = "medium", align = "center",
             color = letter_color(s.letter), wrap = false, grow = true },
      pic("state", 34, 60),
    } } },
  })
  if not ok then omsi.plugin.disable("panel: " .. tostring(why)) end
end

local function refresh()
  if not omsi.has_vehicle() then
    if shown then omsi.ui.remove("pedals"); shown = nil end
    return
  end
  local _, h = omsi.ui.screen()
  if h and h > 0 and h ~= height then height, shown = h, nil end
  if not height then return end
  local s = state()
  if not shown or (shown.gate == nil) ~= (s.gate == nil) then
    build(s)
  else
    for id, v in pairs(s) do
      if v ~= shown[id] then omsi.ui.update("pedals", id, id == "letter" and { text = v, color = letter_color(v) } or { src = v }) end
    end
  end
  shown = s
end

omsi.on("frame", refresh)
omsi.on("vehicle", function() shown, rest = nil, nil; refresh() end)
omsi.on("setting", function(key, value) cfg[key] = value; shown = nil; refresh() end)
omsi.ui.set_menu_item("settings", "Pedal overlay", "tune")
omsi.on("menu_item", function(id) if id == "settings" then omsi.plugin.show_settings() end end)
