-- 命令方案的按键：Tab 在当前节点循环补全下一个字面量 token；回车上屏当前输入并清空循环状态。
-- 返回值：1 已处理，2 交给后续 processor。

local cmds = require("cmds")

local cycle = nil

local function tab(context)
    local input = context.input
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
    local c = cands[index % #cands + 1]
    local text = (base ~= "" and base .. " " or "") .. c.token .. " "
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
        if key:repr() == "Return" then
            cycle = nil
        end
        return 2
    end,
}
