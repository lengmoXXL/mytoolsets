# configs

## 文件内容

```
configs/
├── .gitignore
├── .nvim.lua
├── AGENTS.md -> README.md
├── README.md
├── setup.sh                    # 一键初始化: 默认 --init 基础配置，--nvim 等场景需先 --init
├── sync.sh                     # 遍历 install/ 以 --update 更新已安装的工具与配置（含 # sync: skip 的除外）
├── install/
│   ├── agent-prompts.sh
│   ├── clash-for-linux.sh
│   ├── clashctl.sh
│   ├── cmake.sh
│   ├── codex.sh               # Codex CLI（固定版本）+ config.toml 默认键
│   ├── doc-research.sh         # doc-research CLI（固定 commit）+ doc-research-init
│   ├── fd.sh
│   ├── fonts.sh
│   ├── fzf.sh
│   ├── gh.sh
│   ├── ghostty-config.sh
│   ├── ghostty-terminfo.sh
│   ├── git-prune-merged.sh
│   ├── herdr.sh               # Herdr + 配置（configs/herdr/config.toml）
│   ├── link.sh
│   ├── nvim.sh                # Neovim + 配置（configs/nvim）
│   ├── nvim-ft.sh
│   ├── opencode2.sh           # OpenCode v2（GitHub Release 原生二进制，sha256 校验）+ 主题、opencode.json compaction 默认键、opencode-terminal-progress 插件（OSC 7501）
│   ├── opencode2-auth.py      # OpenCode 凭据导入（sync: skip，手动执行；密钥从 .secrets 解析）
│   ├── ossutil.sh
│   ├── perf-to-profile.sh
│   ├── pi.sh                  # Pi CLI（npm 固定版本）+ 配置与自研 extensions
│   ├── pi-auth.py             # auth.json 合并式更新（sync: skip，手动执行）
│   ├── pj.sh
│   ├── playwright.sh
│   ├── pnpm.sh                # pnpm（npm 固定版本）
│   ├── prd.sh
│   ├── qodercli.sh            # qodercli（官方安装脚本 wrapper，固定版本）
│   ├── ripgrep.sh
│   ├── rime.sh                # 鼠须管 Squirrel（固定版本 pkg）+ 雾凇拼音 rime-ice（nightly full.zip，sha256 校验）+ 极简配置
│   ├── starship.sh             # Starship 提示符 + pure 预设配置 + OSC 133；接管 shell 托管块，检测到 Oh My Zsh / Oh My Bash 先卸载
│   ├── style-check.sh
│   ├── tldr.sh                # tldr 帮助（tealdeer 固定版本 + sha256）+ configs/tldr 自定义页同步
│   ├── tmux.sh                # tmux + 配置（~/.tmux.conf、TPM）
│   ├── tree-sitter.sh
│   ├── uv.sh
│   ├── wangcai-config.sh      # 旺财配置（init.ts 同步；local.ts 机器相关，缺失才生成）
│   ├── webdav.sh              # rclone（固定版本 + sha256）+ webdavctl + 桌面共享目录与本地服务
│   ├── zmux.sh                # zmux（GitHub Release 固定版本，sha256 校验）
│   ├── compiler/               # 语言编译器/运行时
│   │   ├── clang.sh
│   │   ├── go.sh
│   │   ├── java.sh             # Temurin JDK（固定版本，sha256 校验）→ ~/.local/java
│   │   ├── node.sh
│   │   ├── python.sh
│   │   ├── rust.sh
│   │   └── zig.sh
│   ├── lsp/
│   │   ├── bash-lsp.sh
│   │   ├── clice.sh
│   │   ├── java-lsp.sh         # jdtls（固定版本，sha256 校验）→ ~/.local/jdtls，需 Java 25+
│   │   ├── kotlin-lsp.sh       # JetBrains kotlin-lsp（固定版本，sha256 校验，仅 macOS）→ ~/.local/kotlin-lsp
│   │   ├── lua-lsp.sh
│   │   ├── markdown-oxide.sh
│   │   ├── pyright-lsp.sh
│   │   ├── rust-analyzer-lsp.sh
│   │   ├── starpls-lsp.sh
│   │   ├── typescript-lsp.sh
│   │   └── typos-lsp.sh
│   └── skill/                  # skill 安装
│       ├── archify.sh          # 画图 skill（固定 commit）+ ~/.agents/skills/archify
│       ├── cli-cgi.sh          # 标准 CGI app（CLI/MCP 后端，需要登录时含 auth）skill + ~/.agents/skills/cli-cgi
│       ├── code-style.sh       # 代码/文档/产品体验检查 skill + ~/.agents/skills/code-style（卸载旧 product-style）
│       ├── code-writing.sh     # 代码编写 skill + ~/.agents/skills/code-writing（清理旧 refine-code）
│       ├── doc-writing.sh      # 文档写作 skill + ~/.agents/skills/doc-writing（清理旧 attention-report、code-report）
│       ├── neovim-skill.sh
│       └── refine.sh           # 共享 refine skill + ~/.agents/skills/refine（清理各 agent 旧副本）
├── configs/
│   ├── agents/
│   │   ├── command-examples.md
│   │   ├── editing-constraints.md
│   │   ├── file-links.md
│   │   ├── git-safety.md
│   │   ├── inline-functions.md
│   │   ├── plain-file-paths.md
│   │   ├── response-style.md
│   │   └── small-fixes.md     # 所有 agent：顺手发现的小问题直接修
│   ├── ghostty/
│   │   └── config
│   ├── herdr/
│   │   └── config.toml
│   ├── nvim/
│   │   ├── init.lua
│   │   └── lua/
│   │       ├── buffer_columns.lua
│   │       ├── project_filetypes.lua
│   │       ├── project_state.lua
│   │       ├── snacks_tab.lua
│   │       ├── snacks_terminal.lua
│   │       ├── plugins/
│   │       │   └── ...
│   │       └── themes/
│   │           └── ...
│   ├── opencode2/
│   │   ├── auth.json          # 凭据模板：integrationID → ${provider}（.secrets/ai-providers.json）
│   │   └── themes/
│   │       └── wangcai.json   # 匹配旺财 app 配色（暗色 WangCai / 浅色 GitHub 令牌）
│   ├── pi/
│   │   ├── auth.json
│   │   ├── settings.json
│   │   ├── models.json
│   │   ├── pi-plan-mode.json
│   │   ├── zentui.json
│   │   ├── agents/
│   │   │   ├── refine-checker.md
│   │   │   └── worker.md
│   │   ├── extensions/
│   │   │   ├── flat-editor.ts.disabled
│   │   │   ├── herdr-agent-state.ts  # herdr 状态上报集成（herdr 管理，升级时从 herdr integration install pi 重新同步）
│   │   │   ├── link-pi-types.sh
│   │   │   └── tsconfig.json
│   │   └── themes/
│   │       ├── gray.json
│   │       └── gray-light.json
│   ├── rime/
│   │   ├── default.custom.yaml
│   │   └── squirrel.custom.yaml
│   ├── starship/
│   │   └── starship.toml
│   ├── tldr/
│   │   └── pages/
│   │       └── tcpdump.patch.md   # 官方页追加示例（-vvv）
│   ├── tmux/
│   │   └── tmux.conf
│   └── wangcai/
│       ├── init.ts
│       └── local.ts
├── skills/
│   ├── cli-cgi/
│   │   └── ...               # 把 CLI 命令或 MCP 工具封装成标准 CGI app（需要登录时含 auth 子命令）
│   ├── code-style/
│   │   └── ...
│   ├── code-writing/
│   │   └── ...               # 代码编写：Easy to Understand、Consistency、Appropriate Complexity
│   ├── doc-writing/
│   │   └── ...               # 文档写作：结构、内容、HTML 输出与校验
│   ├── refine/
│   │   └── SKILL.md           # 通用修改→检查循环，opencode/codex/pi 共享
│   └── tests/
│       ├── AGENTS.md          # 测试约定：skill 写通用原则，case expect 写具体问题
│       └── run.py             # skill 回归测试
└── tools/
    ├── build-perf-to-profile.sh
    ├── common.sh                # install 脚本共享函数（confirm_update / managed block / write-if-changed）
    ├── doc-research-init.sh      # 初始化文献调研项目（raw/tr/dist + 工作流 README）
    ├── git-prune-merged.sh
    ├── latest-version.sh        # 查询工具的上游最新版本（--all 列出全部）
    ├── link.sh                  # 文本中的路径 -> OSC 8 终端超链接（存在性校验）
    ├── nvim_ft.py               # 按 git URL 管理 Neovim filetype
    ├── pj/                      # 仓库命令工具
    │   └── ...
    ├── prd/                     # 本机文件 HTTP 预览工具
    │   ├── src/preview_server.ts
    │   └── ...
    ├── rime_userdict.py         # 管理 Rime 用户词典（rime_ice.userdb）：列出（--limit/--offset 分页）、按拼音查询、导出、增删与词频；操作时自动退出并重启 Squirrel
    ├── secrets.sh               # 同步 provider API keys
    ├── style-check.sh
    ├── tcc-reset.sh             # TCC 授权同步（App 更新时清旧记录，逐项检查/申请权限，可重复执行）
    └── webdavctl.sh             # 管理本地 WebDAV 服务（start/stop/restart/status/url）
```

## install 脚本约束

新增 `install/` 脚本须遵守以下协议，才能接入 `setup.sh` / `sync.sh`：

- **一件事**：一个脚本只装一个工具；缺依赖时报错并指引对应脚本，不自动安装
- **固定版本**：版本/commit/tag 写成脚本常量，不查最新版；无版本输出的写入 `~/.local/share/configs-setup/versions/` 比对；升级前用 `tools/latest-version.sh` 查上游版本
- **CN=1**：走国内代理/镜像，读取处直接 `[[ "${CN:-}" == "1" ]]`，不加 `-cn` 参数
- **--update**：未安装则跳过；已安装且不一致时先 `confirm_update` 再执行
- **--remove**：卸载该脚本安装的文件/目录/托管块，先 `confirm_remove` 再执行；删除用 `remove_file` / `remove_dir` / `remove_managed_block`（`tools/common.sh`）
- **文本修改**：文件内片段用 `write_managed_block`，整文件用 `write_file_if_changed`，目录用 `rsync -ai --delete`（先 dry-run 列差异再确认）；函数在 `tools/common.sh`，脚本开头 `source`
- **sync 豁免**：构建型/交互型脚本在头部加 `# sync: skip`
- **bash 3.2**（macOS 自带）：`$VAR` 后紧贴多字节字符写 `${VAR}`；`set -u` 下空数组展开前用 `${#arr[@]}` 守卫
