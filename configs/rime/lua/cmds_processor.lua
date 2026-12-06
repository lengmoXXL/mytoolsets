-- 命令方案的按键：Tab 在当前节点循环补全下一个字面量 token；
-- 下拉只有参数提示时空格上屏当前输入，其余情况空格作为普通输入。
-- 返回值：1 已处理，2 交给后续 processor。

local cmds = require("cmds")

local cycle = nil

local function tab(context)
    local input = context.input
    -- 词库变了会重建 trie，循环里缓存的节点失效，从头开始
    if cmds.sync() then
        cycle = nil
    end
    local nodes, prefix, index, base
    if cycle and cycle.input == input then
        -- 输入没变：接着上一轮的位置换下一个
        nodes, prefix, index, base = cycle.nodes, cycle.prefix, cycle.index, cycle.base
    else
        nodes, prefix, base = cmds.locate(input)
        index = 0
    end
    local cands = cmds.completions(nodes, prefix)
    if #cands == 0 then
        return
    end
    local item = cands[index % #cands + 1]
    local text = (base ~= "" and base .. " " or "") .. item.text
    cycle = { input = text, base = base, nodes = nodes, prefix = prefix, index = index + 1 }
    context:clear()
    context:push_input(text)
end

return {
    func = function(key, env)
        local context = env.engine.context
        if not context:is_composing() then
            cycle = nil
            return 2
        end
        if key:release() then
            return 2
        end
        if key:repr() == "Tab" then
            tab(context)
            return 1
        end
        if key:repr() == "space" then
            local items, placeholders = cmds.dropdown(context.input)
            if #items == 0 and #placeholders > 0 then
                context:commit()
                return 1
            end
        end
        return 2
    end,
}
