-- 命令补全：词库描述自动机，每行一个 token 路径，可带 :注释 标注路径最后一个 token 的语义。
-- 选项（以 - 开头的 token）挂在当前节点上，顺序任意；其余 token 按声明顺序进 trie（子命令、位置参数）。
-- 候选是当前位置可补全的下一个 token；停在参数前时先给一条带注释的参数提示，占位符不进输入、不上屏。
-- Tab 循环补全下一个 token（见 cmds_processor.lua）；补充词库 cmds.user.txt 见 tools/cmds.py。

local DICT, FIG_DICT, USER_DICT = "cmds.txt", "cmds.fig.txt", "cmds.user.txt"
-- 注释优先级：声明把优先级抬到不低于它的文件，注释只在不低于当前优先级时写入
local FILES = {
    { name = DICT, prio = 2 },
    { name = FIG_DICT, prio = 1 },
    { name = USER_DICT, prio = 3 },
}

local function new_node(parent)
    return { parent = parent, lit = {}, order = {}, opts = {}, opt_order = {} }
end

local function declare(target, note, prio)
    if prio > (target.prio or 0) then
        target.prio = prio
    end
    if note and prio >= target.prio then
        target.note = note
    end
end

local function is_option(tok)
    return tok:sub(1, 1) == "-" and #tok > 1
end

-- token 声明的子节点：占位符按名字复用（先写的名字为准），字面量按 | 分隔的别名共用一个节点
local function child_of(n, tok)
    local name, variadic = tok:match("^<([^<>]+)(%.%.%.)>$")
    if not name then
        name = tok:match("^<([^<>]+)>$")
    end
    if name then
        if not n.ph then
            n.ph = new_node(n)
            n.ph.name = name
        end
        if variadic then
            n.ph.variadic = true
        end
        return n.ph
    end
    local child
    for alias in tok:gmatch("[^|]+") do
        child = child or n.lit[alias] or new_node(n)
        child.literal = true
        if not n.lit[alias] then
            n.lit[alias] = child
            n.order[#n.order + 1] = alias
        end
    end
    return child
end

-- 选项 token：名字（| 分隔别名）[标记][=值[?][=值[?]...]]
-- 标记：* 可重复；^ 传给子命令；!{a,b} 与这些选项互斥；值后的 ? 表示该值可省略
local function parse_option(tok)
    local names, values = tok:match("^([^=]+)=(.*)$")
    if not names then
        names, values = tok, ""
    end
    local exclusive = names:match("!{(.-)}") or ""
    names = names:gsub("!{.-}", "")
    local flags = names:match("[%*^]+$") or ""
    names = names:gsub("[%*^]+$", "")
    local list, slots = {}, {}
    for name in names:gmatch("[^|]+") do
        list[#list + 1] = name
    end
    for value in values:gmatch("[^=]+") do
        local optional = value:sub(-1) == "?"
        slots[#slots + 1] = { tok = optional and value:sub(1, -2) or value, optional = optional }
    end
    return list, flags, exclusive, slots
end

local function option_at(n, names)
    local o
    for _, name in ipairs(names) do
        o = o or n.opts[name]
    end
    o = o or { names = {}, exclusive = {} }
    for _, name in ipairs(names) do
        if not n.opts[name] then
            n.opts[name] = o
            n.opt_order[#n.opt_order + 1] = name
            o.names[#o.names + 1] = name
        end
    end
    return o
end

local root, loaded = new_node(), ""

local function insert(tokens, note, prio)
    local n, target = root, root
    for _, tok in ipairs(tokens) do
        if is_option(tok) then
            local names, flags, exclusive, slots = parse_option(tok)
            local o = option_at(n, names)
            o.repeatable = o.repeatable or flags:find("*", 1, true) ~= nil
            o.persistent = o.persistent or flags:find("^", 1, true) ~= nil
            for other in exclusive:gmatch("[^,]+") do
                o.exclusive[other] = true
            end
            target = o
            local slot = o.node
            if #slots > 0 and not slot then
                slot = new_node(n)
                o.node = slot
            end
            for _, s in ipairs(slots) do
                slot.optional = s.optional
                target = child_of(slot, s.tok)
                slot = target
            end
        else
            n = child_of(n, tok)
            target = n
        end
    end
    declare(target, note, prio)
end

local function tokenize(path)
    local tokens = {}
    for tok in path:gmatch("%S+") do
        tokens[#tokens + 1] = tok
    end
    return tokens
end

-- 切成完整 token 和末尾残词；有尾随空格时残词为空
local function split(input)
    local done = tokenize(input)
    local partial = ""
    if input ~= "" and not input:match("%s$") then
        partial = table.remove(done) or ""
    end
    return done, partial
end

local function find_option(n, name)
    while n do
        local o = n.opts[name]
        if o then
            return o
        end
        n = n.parent
    end
end

local function has_slots(n)
    return n.ph ~= nil or next(n.lit) ~= nil
end

-- 在节点上消化一个 token：选项（含 --opt=value）、-- 之后的纯位置参数、子命令或占位符
local function step(s, tok, used, add)
    if tok == "--" then
        add(s.n, nil, true)
        return true
    end
    if not s.noopt then
        local name = tok:match("^(%-[^=]+)=")
        local o = find_option(s.n, name or tok)
        if o then
            if name and not o.node then
                return false
            end
            used[o] = true
            if name then
                add(s.n, nil, s.noopt)
            else
                add(s.n, o.node, s.noopt)
            end
            return true
        end
    end
    -- 可变占位符吸收所有未声明为选项的 token；它下面的字面量是可重复的关键字，命中后仍停在原地
    if s.n.variadic then
        add(s.n, nil, s.noopt)
        return true
    end
    local child = s.n.lit[tok] or s.n.ph
    if child then
        add(child, nil, s.noopt)
        -- 命中字面量时也保留可变占位符分支，让表达式里的原语和运算符可以重复
        if s.n.ph and s.n.ph.variadic then
            add(s.n.ph, nil, s.noopt)
        end
        return true
    end
    return false
end

-- 完整 token 走自动机：选项无序、值跟着选项，其余按 trie；走不通返回空表
local function walk(tokens)
    local states = { { n = root } }
    local used = {}
    for _, tok in ipairs(tokens) do
        local nxt, seen = {}, {}
        local function add(n, v, noopt)
            local key = tostring(n) .. tostring(v) .. (noopt and "x" or "")
            if not seen[key] then
                seen[key] = true
                nxt[#nxt + 1] = { n = n, v = v, noopt = noopt }
            end
        end
        for _, s in ipairs(states) do
            local v = s.v
            -- 等值：可省略的值或可变值遇到 - 开头的 token 就结束；可变值槽吸收其余 token 并继续等下一个值
            if v and not (tok:sub(1, 1) == "-" and (v.optional or v.variadic)) then
                local child = v.variadic and v or v.lit[tok] or v.ph
                if child then
                    add(s.n, (child.variadic or has_slots(child)) and child or nil, s.noopt)
                elseif not step(s, tok, used, add) then
                    -- 选项的值不在词库里：按自由文本吃掉
                    add(s.n, nil, s.noopt)
                end
            else
                step(s, tok, used, add)
            end
        end
        if #nxt == 0 then
            return {}, used
        end
        states = nxt
    end
    return states, used
end

-- 删除行按 token 前缀匹配：别名按任一名字算，选项按名字算（不管带不带值）
local function covers(del, path)
    for i, tok in ipairs(del) do
        if not path[i] then
            return false
        end
        local hit = false
        for _, name in ipairs(parse_option(path[i])) do
            hit = hit or name == tok
        end
        if not hit then
            return false
        end
    end
    return true
end

-- 读入 FILES 里的词库文件；内容变了就重建自动机，返回是否重建
local function sync()
    local contents, chunks = {}, {}
    for _, file in ipairs(FILES) do
        local f = io.open(rime_api:get_user_data_dir() .. "/" .. file.name, "r")
        contents[file.name] = f and f:read("a") or ""
        chunks[#chunks + 1] = contents[file.name]
        if f then
            f:close()
        end
    end
    local text = table.concat(chunks, "\n")
    if text == loaded then
        return false
    end
    loaded = text
    root = new_node()
    local declared, order = {}, {}
    -- 无注释的声明不抹掉已有注释，但会挡住后面更低优先级的注释；删除行去掉该路径及其下所有路径，之后重新声明的排到末尾
    for _, file in ipairs(FILES) do
        for line in contents[file.name]:gmatch("[^\n]+") do
            local del = line:match("^%- (.+)$")
            local path, note = line:match("^(.*):([^:]+)$")
            if del then
                local tokens = tokenize(del)
                for i = #order, 1, -1 do
                    if covers(tokens, tokenize(order[i])) then
                        declared[order[i]] = nil
                        table.remove(order, i)
                    end
                end
            elseif not line:match("^#") then
                path = path or line
                local cur = declared[path]
                if not cur then
                    cur = {}
                    declared[path] = cur
                    order[#order + 1] = path
                end
                declare(cur, note, file.prio)
            end
        end
    end
    for _, path in ipairs(order) do
        local cur = declared[path]
        insert(tokenize(path), cur.note, cur.prio)
    end
    return true
end

-- 输入 -> 当前状态集合、已用选项、残词和已完成 token 的文本
local function locate(input)
    local done, partial = split(input)
    local states, used = walk(done)
    return states, used, partial, table.concat(done, " ")
end

-- 当前位置以 prefix 开头的 token（带注释），按词库顺序：子命令和位置参数、选项、选项的值
local function completions(states, used, prefix)
    local seen, list = {}, {}
    local function push(text, note)
        if not seen[text] and text:sub(1, #prefix) == prefix then
            seen[text] = true
            list[#list + 1] = { text = text, note = note }
        end
    end
    local used_names, exclusive_names = {}, {}
    for o in pairs(used) do
        for _, name in ipairs(o.names) do
            used_names[name] = true
        end
        for name in pairs(o.exclusive) do
            exclusive_names[name] = true
        end
    end
    local function visible(o)
        if used[o] and not o.repeatable then
            return false
        end
        for _, name in ipairs(o.names) do
            if exclusive_names[name] then
                return false
            end
        end
        for name in pairs(o.exclusive) do
            if used_names[name] then
                return false
            end
        end
        return true
    end
    local function literals(n)
        for _, tok in ipairs(n.order) do
            push(tok, n.lit[tok].note)
        end
    end
    local function node_items(n, noopt)
        literals(n)
        -- 选项取自当前节点到所属命令节点（最近的字面量祖先），再往上的只有标记 ^ 的才算
        local limit = n
        while limit and not limit.literal do
            limit = limit.parent
        end
        local within = true
        while n and not noopt do
            for _, name in ipairs(n.opt_order) do
                local o = n.opts[name]
                if (within or o.persistent) and visible(o) then
                    push(name, o.note)
                end
            end
            if n == limit then
                within = false
            end
            n = n.parent
        end
    end
    for _, s in ipairs(states) do
        if s.v then
            literals(s.v)
            if s.v.optional then
                node_items(s.n, s.noopt)
            end
        else
            node_items(s.n, s.noopt)
        end
    end
    return list
end

-- 当前位置等待输入的占位符：位置参数的，或刚输入的选项的值的
local function placeholders(states)
    local seen, list = {}, {}
    local function push(ph)
        if ph and not seen[ph.name] then
            seen[ph.name] = true
            list[#list + 1] = ph
        end
    end
    for _, s in ipairs(states) do
        if s.v then
            push(s.v.variadic and s.v or s.v.ph)
            if s.v.optional then
                push(s.n.ph)
            end
        else
            push(s.n.variadic and s.n or s.n.ph)
        end
    end
    return list
end

-- 输入 -> 下拉内容：可补全的 token，和等待输入的占位符；先同步词库，文件变了就重建自动机
local function dropdown(input)
    sync()
    local states, used, partial = locate(input)
    local items = completions(states, used, partial)
    return items, partial == "" and placeholders(states) or {}
end

local function translate(input, seg)
    local items, hints = dropdown(input)
    -- 参数提示排在最前，候选多时也能在第一页看到
    for _, ph in ipairs(hints) do
        local comment = "<" .. ph.name .. ">"
        if ph.note then
            comment = comment .. " " .. ph.note
        end
        yield(Candidate("cmd", seg.start, seg._end, input, comment))
    end
    for _, item in ipairs(items) do
        -- comment 参数必填，缺省时 librime-lua 报 string expected
        yield(Candidate("cmd", seg.start, seg._end, item.text, item.note or ""))
    end
end

return {
    sync = sync,
    locate = locate,
    completions = completions,
    dropdown = dropdown,
    func = translate,
}
