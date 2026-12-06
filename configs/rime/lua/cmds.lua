-- 命令补全：词库（模板<TAB>描述）编译成 trie，候选是当前节点下可补全的下一个 token。
-- Tab 循环补全下一个字面量 token（见 cmds_processor.lua）；占位符 <name> 不出候选、不进输入。
-- 补充词库 cmds.user.txt 覆盖或删除基础词条（见 tools/cmds.py）。

local DICT, USER_DICT = "cmds.txt", "cmds.user.txt"

local function new_node()
    return { lit = {}, order = {} }
end

local root, loaded = new_node(), ""

local function insert(tokens)
    local n = root
    for _, tok in ipairs(tokens) do
        local child
        if tok:match("^<[^<>]+>$") then
            child = n.ph
            if not child then
                child = new_node()
                n.ph = child
            end
        else
            child = n.lit[tok]
            if not child then
                child = new_node()
                n.lit[tok] = child
                n.order[#n.order + 1] = tok
            end
        end
        n = child
    end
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
    local entries = {}
    local function find(tpl)
        for i, e in ipairs(entries) do
            if e == tpl then
                return i
            end
        end
    end
    for line in text:gmatch("[^\n]+") do
        local tpl = line:match("^([^\t]+)\t")
        local del = line:match("^%- (.+)$")
        if tpl then
            entries[find(tpl) or #entries + 1] = tpl
        elseif del then
            local i = find(del)
            if i then
                table.remove(entries, i)
            end
        end
    end
    for _, tpl in ipairs(entries) do
        local tokens = {}
        for tok in tpl:gmatch("%S+") do
            tokens[#tokens + 1] = tok
        end
        insert(tokens)
    end
    return true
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

-- 输入 -> 当前节点集合、残词和已完成 token 的文本
local function locate(input)
    local done, partial = split(input)
    return walk(done), partial, table.concat(done, " ")
end

-- 当前节点下以 prefix 开头的字面量 token，按词库顺序
local function completions(nodes, prefix)
    local seen, list = {}, {}
    for _, n in ipairs(nodes) do
        for _, tok in ipairs(n.order) do
            if not seen[tok] and tok:sub(1, #prefix) == prefix then
                seen[tok] = true
                list[#list + 1] = tok
            end
        end
    end
    return list
end

local function translate(input, seg)
    sync()
    local nodes, partial = locate(input)
    for _, token in ipairs(completions(nodes, partial)) do
        -- comment 参数必填，缺省时 librime-lua 报 string expected
        yield(Candidate("cmd", seg.start, seg._end, token, ""))
    end
end

return {
    sync = sync,
    locate = locate,
    completions = completions,
    func = translate,
}
