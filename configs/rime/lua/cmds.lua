-- 命令候选：静态参数释义表 + zsh 历史常用组合。
-- 打命令名（如 tcpdump）出参数候选，comment 显示解释；回车上屏原文。

local static = {
  tcpdump = {
    { "-tttt", "绝对时间戳：年-月-日 时:分:秒.微秒" },
    { "-n", "不解析主机名；-nn 连端口也不解析" },
    { "-i en0", "指定网卡；any 抓所有接口" },
    { "-w out.pcap", "写入 pcap 文件，Wireshark 可打开" },
    { "-c 100", "抓满 100 个包后退出" },
  },
  git = {
    { "log --oneline --graph", "单行图形化历史" },
    { "diff --staged", "看已暂存的改动" },
    { "status --short", "精简状态" },
  },
  curl = {
    { "-fsSL", "失败静默、跟随重定向、显示错误" },
    { "-o out.bin", "保存到文件" },
    { "-w '%{http_code}'", "末尾输出状态码" },
  },
}

local cache = {}

-- 统计历史里该命令最常用的参数组合；首次查询读全文件，结果按命令缓存
local function history_combos(cmd)
  local f = io.open((os.getenv("HOME") or "") .. "/.zsh_history", "rb")
  if not f then return {} end
  local counts = {}
  for line in f:lines() do
    local body = line:match("^: %d+:%d+;(.*)$") or line
    if body:match("^" .. cmd .. "%s") then
      local args = body:sub(#cmd + 2):gsub("%s+$", "")
      if args ~= "" then counts[args] = (counts[args] or 0) + 1 end
    end
  end
  f:close()
  local ranked = {}
  for args, n in pairs(counts) do ranked[#ranked + 1] = { args, n } end
  table.sort(ranked, function(a, b) return a[2] > b[2] end)
  local out = {}
  for i = 1, math.min(5, #ranked) do
    out[i] = { ranked[i][1], "历史用过 " .. ranked[i][2] .. " 次" }
  end
  return out
end

local function entries(cmd)
  if cache[cmd] then return cache[cmd] end
  local out = {}
  for _, e in ipairs(static[cmd] or {}) do out[#out + 1] = e end
  for _, e in ipairs(history_combos(cmd)) do out[#out + 1] = e end
  cache[cmd] = out
  return out
end

return function(input, seg, env)
  if not input:match("^[%w_-]+$") then return end
  for _, e in ipairs(entries(input)) do
    yield(Candidate("cmd", seg.start, seg._end, e[1], e[2]))
  end
end
