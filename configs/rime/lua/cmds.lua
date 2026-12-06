-- 命令补全：词库描述自动机，每行一个 token 路径，可带 :注释 标注路径最后一个 token 的语义。
-- 候选是当前节点下可补全的下一个 token；停在参数前时另出一条带注释的提示，占位符不进输入、不上屏。
-- Tab 循环补全下一个字面量 token（见 cmds_processor.lua）；补充词库 cmds.user.txt 见 tools/cmds.py。

local DICT, USER_DICT = "cmds.txt", "cmds.user.txt"

local function new_node()
    return { lit = {}, order = {} }
end

local root, loaded = new_node(), ""

local function insert(tokens, note)
    local n = root
    for _, tok in ipairs(tokens) do
        local name = tok:match("^<([^<>]+)>$")
        if name then
            if not n.ph then
                n.ph = new_node()
                n.ph.name = name
            end
            n = n.ph
        else
            if not n.lit[tok] then
                n.lit[tok] = new_node()
                n.order[#n.order + 1] = tok
            end
            n = n.lit[tok]
        end
    end
    if note then
        n.note = note
    end
end

-- 切成完整 token 和末尾残词；有尾随空格时残词为空
local function split(input)
    local done = {}
    for tok in input:gmatch("%S+") do
        done[#done + 1] = tok
    end
    local partial = ""
    if input ~= "" and not input:match("%s$") then
        partial = table.remove(done) or ""
    end
    return done, partial
end

-- 完整 token 走 trie：字面量要相等，否则由占位符吃掉；走不通返回空表
local function walk(tokens)
    local cur = { root }
    for _, tok in ipairs(tokens) do
        local nxt = {}
        for _, n in ipairs(cur) do
            local child = n.lit[tok] or n.ph
            if child then
                nxt[#nxt + 1] = child
            end
        end
        if #nxt == 0 then
            return {}
        end
        cur = nxt
    end
    return cur
end

-- 读入两个词库文件；内容变了就重建 trie，返回是否重建
local function sync()
    local content = {}
    for _, name in ipairs({ DICT, USER_DICT }) do
        local f = io.open(rime_api:get_user_data_dir() .. "/" .. name, "r")
        if f then
            content[#content + 1] = f:read("a")
            f:close()
        end
    end
    local text = table.concat(content, "\n")
    if text == loaded then
        return false
    end
    loaded = text
    root = new_node()
    local declared, order = {}, {}
    -- 后写的注释覆盖先写的；无注释的声明不抹掉已有注释；删除行去掉路径和注释
    for line in text:gmatch("[^\n]+") do
        local del = line:match("^%- (.+)$")
        local path, note = line:match("^(.*):([^:]+)$")
        if del then
            declared[del] = nil
            for i, p in ipairs(order) do
                if p == del then
                    table.remove(order, i)
                    break
                end
            end
        elseif not line:match("^#") then
            path = path or line
            if declared[path] == nil then
                order[#order + 1] = path
            end
            declared[path] = note or declared[path] or false
        end
    end
    for _, path in ipairs(order) do
        local note = declared[path]
        local tokens = {}
        for tok in path:gmatch("%S+") do
            tokens[#tokens + 1] = tok
        end
        insert(tokens, note)
    end
    return true
end

-- 输入 -> 当前节点集合、残词和已完成 token 的文本
local function locate(input)
    local done, partial = split(input)
    return walk(done), partial, table.concat(done, " ")
end

-- 当前节点下以 prefix 开头的字面量 token（带注释），按词库顺序
local function completions(nodes, prefix)
    local seen, list = {}, {}
    for _, n in ipairs(nodes) do
        for _, tok in ipairs(n.order) do
            if not seen[tok] and tok:sub(1, #prefix) == prefix then
                seen[tok] = true
                list[#list + 1] = { text = tok, note = n.lit[tok].note }
            end
        end
    end
    return list
end

-- 输入 -> 下拉内容：可补全的 token，和等待输入的占位符；先同步词库，文件变了就重建 trie
local function dropdown(input)
    sync()
    local nodes, partial = locate(input)
    local items = completions(nodes, partial)
    local placeholders, seen = {}, {}
    if partial == "" then
        for _, n in ipairs(nodes) do
            local ph = n.ph
            if ph and not seen[ph.name] then
                seen[ph.name] = true
                placeholders[#placeholders + 1] = ph
            end
        end
    end
    return items, placeholders
end

local function translate(input, seg)
    local items, placeholders = dropdown(input)
    for _, item in ipairs(items) do
        -- comment 参数必填，缺省时 librime-lua 报 string expected
        yield(Candidate("cmd", seg.start, seg._end, item.text, item.note or ""))
    end
    for _, ph in ipairs(placeholders) do
        local comment = "<" .. ph.name .. ">"
        if ph.note then
            comment = comment .. " " .. ph.note
        end
        yield(Candidate("cmd", seg.start, seg._end, input, comment))
    end
end

return {
    sync = sync,
    locate = locate,
    completions = completions,
    dropdown = dropdown,
    func = translate,
}
