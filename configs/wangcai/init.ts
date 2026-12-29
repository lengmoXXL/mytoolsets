// Core 启动配置。字段说明见 ~/.local/share/wangcai/src/README.md。
import type { Config, KeyContext, Machine } from 'wangcai.api';
// network 与 machines 随机器不同，放在同目录 local.ts：install 脚本缺失时生成、存在则不覆盖。
import local from './local.ts';

// 当前工作区的机器、目录与类型；没有工作区在前时给 undefined。
async function front({ machine, request }: KeyContext) {
  const m = machine();
  const { workspaces, active } = await request('terminal-agent', 'config') as {
    workspaces: { id: string; cwd?: string; type?: string }[]; active?: string;
  };
  const w = workspaces.find((item) => item.id === active);
  return m && w ? { machine: m, id: w.id, cwd: w.cwd, type: w.type } : undefined;
}

export default {
  // DejaVuSansM Nerd Font 可用 install/fonts.sh 的 dejavu 安装；中文回退到等宽的
  // TsangerYunHei（install/fonts.sh yunhei），CJK 占 2 宽，表格边框才与文字对齐。
  font: { family: '"DejaVuSansM Nerd Font Mono", "TsangerYunHei", monospace' },
  network: local.network,
  workspaces: [
    { id: 'terminal-agent',
      repo: 'https://github.com/lengmoXXL/WangCai-terminal-agent',
      // codex 默认 yolo：权限写在 ~/.codex/config.toml（install/codex.sh），不用 CLI flag，remote resume 才不拒绝。
      config: { machines: local.machines, codex: { enabled: true } },
    },
  ],
  tabs: [
    // 目录遍历归它：点一个文件就发 onclick，由 editor 接住。
    { id: 'files', repo: 'https://github.com/lengmoXXL/WangCai-files' },
    // 一次读一个文件：语言服务、vim 键，点页头的「预览」把文件交给 preview。
    { id: 'editor', repo: 'https://github.com/lengmoXXL/WangCai-editor',
      config: { fontSizes: { markdown: { size: 13, codeSize: 12 } }, lsp: {
        // 根目录按最近的 .git 或 markers 找；默认 markers 含 CMakeLists.txt，bazel 外部依赖
        // （如 spdlog）自带 CMakeLists.txt 会被当成独立根另起服务。只认 compile_commands.json，
        // 依赖文件沿 external/ 向上归到主仓库（.git 始终参与找根）。
        c: { command: ['clice', 'serve'], markers: ['compile_commands.json'] },
        cpp: { command: ['clice', 'serve'], markers: ['compile_commands.json'] },
      } },
    },
    // 图片、Markdown 与 HTML 由它渲染。
    { id: 'preview', repo: 'https://github.com/lengmoXXL/WangCai-preview' },
    { id: 'git', repo: 'https://github.com/lengmoXXL/WangCai-git' },
    { id: 'terminal', repo: 'https://github.com/lengmoXXL/WangCai-terminal' },
  ],
  keys: {
    '<leader>bf': { command: 'worktree.fork', desc: ['worktree', 'fork'], global: true },
    '<leader>bd': { command: 'worktree.remove', desc: ['worktree', '删除'], global: true },
    '<leader>gj': { command: 'report.jump', desc: ['goto', '跳到引用的代码'], global: true },
    '<leader>cc': { command: 'wiki.open', desc: ['wiki', '打开或创建 [[链接]] 文件'], global: true },
    '<leader>ww': { command: 'window.detach', desc: ['window', '拆出窗口'], global: true },
    '<leader>wo': { command: 'window.newWorkspace', desc: ['window', '新开当前工作区窗口'], global: true },
    '<leader>wth': { command: 'window.toggleMain', desc: ['window', 'toggle', '切换主区域'], global: true },
    '<leader>wtl': { command: 'window.toggleSidebar', desc: ['window', 'toggle', '切换右侧栏'], global: true },
    '<leader>wx': { command: 'window.close', desc: ['window', '关闭当前窗口'], global: true },
    '<leader>wq': { command: 'window.closeWorkspace', desc: ['window', '关闭窗口和工作区'], global: true },
  },
  commands: {
    // 输入分支名，在仓库旁边建 worktree：目录是 仓库名-分支名，分支里的 / 换成 -，不会多出目录层级。
    // 分支已存在就检出它，不存在就从当前 HEAD 建。
    'worktree.fork': async (ctx) => {
      const at = await front(ctx);
      if (!at?.cwd) return ctx.notify('前面没有工作区');
      const git = (...args: string[]) => ctx.exec(at.machine, 'git', args, { cwd: at.cwd });
      const top = await git('rev-parse', '--show-toplevel');
      if (top.code !== 0) return ctx.notify('当前目录不在 git 仓库里');
      const branch = (await ctx.input({ title: 'fork：分支名', placeholder: 'feat/xxx' }))?.trim();
      if (!branch) return;
      const dir = `${top.stdout.trim()}-${branch.replace(/\//g, '-')}`;
      const exists = (await git('rev-parse', '--verify', '--quiet', `refs/heads/${branch}`)).code === 0;
      const added = exists ? await git('worktree', 'add', dir, branch) : await git('worktree', 'add', '-b', branch, dir);
      if (added.code !== 0) return ctx.notify(added.stderr.trim());
      await ctx.request('terminal-agent', 'workspace-create', { key: at.machine.id, cwd: dir, type: at.type, after: at.id });
      ctx.notify(`已创建 ${dir}（分支 ${branch}），工作区已打开`);
    },
    // 选一个 worktree，连目录带分支一起删；有未提交改动导致移除失败时，再问一次要不要强制。
    'worktree.remove': async (ctx) => {
      const at = await front(ctx);
      if (!at?.cwd) return ctx.notify('前面没有工作区');
      const git = (cwd: string, ...args: string[]) => ctx.exec(at.machine, 'git', args, { cwd });
      const list = await git(at.cwd, 'worktree', 'list', '--porcelain');
      if (list.code !== 0) return ctx.notify('当前目录不在 git 仓库里');
      const [main, ...rest] = list.stdout.trim().split('\n\n').map((block) => {
        const lines = block.split('\n');
        return {
          path: lines[0].slice('worktree '.length),
          branch: lines.find((l) => l.startsWith('branch refs/heads/'))?.slice('branch refs/heads/'.length),
        };
      });
      if (rest.length === 0) return ctx.notify('没有可删的 worktree');
      const items = rest.map((w) => `${w.branch ?? '(detached)'}  ${w.path}`);
      const chosen = await ctx.pick({ title: '删除哪个 worktree（连同分支）', items });
      if (chosen === undefined) return;
      const target = rest[items.indexOf(chosen)];
      // 从主 worktree 里跑，删的正好是终端当前目录也不受影响。
      let removed = await git(main.path, 'worktree', 'remove', target.path);
      if (removed.code !== 0) {
        const force = await ctx.pick({ title: '移除失败（可能有未提交改动），强制删除？', items: ['强制删除', '取消'] });
        if (force !== '强制删除') return;
        removed = await git(main.path, 'worktree', 'remove', '--force', target.path);
        if (removed.code !== 0) return ctx.notify(removed.stderr.trim());
      }
      // worktree 已删：关掉同机器上 cwd 落在其中的 workspace
      const { workspaces } = await ctx.request('terminal-agent', 'config') as { workspaces: { id: string; machineId: string; cwd?: string }[] };
      for (const w of workspaces) {
        if (w.machineId === at.machine.id && w.cwd && (w.cwd === target.path || w.cwd.startsWith(`${target.path}/`))) {
          await ctx.request('terminal-agent', 'workspace-close', { id: w.id });
        }
      }
      if (target.branch) {
        const dropped = await git(main.path, 'branch', '-D', target.branch);
        if (dropped.code !== 0) return ctx.notify(dropped.stderr.trim());
      }
      ctx.notify(`已删除 ${target.path}${target.branch ? `（分支 ${target.branch}）` : ''}`);
    },
    // 旧版报告 caption 跳转（新报告用 Markdown 链接点击跳转）；与 nvim caption_jump.lua 同逻辑：
    // caption 在代码块下方（`> path:start-end`），光标在 caption 行或块内时跳到引用处
    // （块内第 N 行 -> start+N-1），路径相对报告所在目录。
    'report.jump': async (ctx) => {
      const at = await ctx.request('editor', 'cursor') as { machine: Machine; path: string; line: number } | undefined;
      if (!at) return ctx.notify('编辑器里没有打开的文件');
      try {
        // editor 的 read 返回 { text }，图片、超大文件、缺失文件没有 text
        const result = await ctx.request('editor', 'read', { machine: at.machine, path: at.path }) as { text?: string; reason?: string; notText?: string };
        if (result.text === undefined) return ctx.notify(result.reason ?? result.notText ?? '读不到这个文件');
        const lines = result.text.split('\n');
        const parse = (s: string) => {
          const t = /^\s*>\s*(.*?)\s*$/.exec(s)?.[1];
          if (!t) return undefined;
          const m = /^(.*):(\d+)-(\d+)$/.exec(t) ?? /^(.*):(\d+)$/.exec(t);
          return m && m[1] ? { path: m[1], start: +m[2], end: +(m[3] ?? m[2]) } : undefined;
        };
        let cap = parse(lines[at.line - 1] ?? '');
        if (!cap) {
          let open = at.line;
          while (open > 1 && !/^\s*```/.test(lines[open - 1])) open--;
          let close = at.line + 1;
          while (close <= lines.length && !/^\s*```/.test(lines[close - 1])) close++;
          if (/^\s*```/.test(lines[open - 1] ?? '') && close <= lines.length && close > open) {
            let c = close + 1;
            while (c <= lines.length && /^\s*$/.test(lines[c - 1])) c++;
            cap = parse(lines[c - 1] ?? '');
            if (cap && at.line > open) cap.start = Math.min(cap.start + at.line - open - 1, cap.end);
          }
        }
        if (!cap) return ctx.notify('光标不在引用块里');
        const base = at.path.slice(0, at.path.lastIndexOf('/')) || '/';
        const target = await ctx.request('editor', 'resolve', { machine: at.machine, path: cap.path, base }) as { path: string };
        await ctx.publish('onclick', { type: 'file', machine: at.machine, path: target.path, line: cap.start });
      } catch (e) {
        ctx.notify(e instanceof Error ? e.message : String(e));
      }
    },
    // markdown 的 [[链接]]：在当前文件目录打开同名文件（无扩展名补 .md），不存在建空文件，已存在直接打开。
    'wiki.open': async (ctx) => {
      try {
        const at = await ctx.request('editor', 'cursor') as { machine: Machine; path: string; line: number; column: number } | undefined;
        if (!at) return ctx.notify('编辑器里没有打开的文件');
        if (!at.path.endsWith('.md')) return ctx.notify('只在 markdown 文件里生效');
        const result = await ctx.request('editor', 'read', { machine: at.machine, path: at.path }) as { text?: string; reason?: string; notText?: string };
        if (result.text === undefined) return ctx.notify(result.reason ?? result.notText ?? '读不到这个文件');
        const line = result.text.split('\n')[at.line - 1] ?? '';
        const col = at.column - 1;
        let body: string | undefined;
        for (const m of line.matchAll(/\[\[([^\]]+)\]\]/g)) {
          const start = m.index ?? 0;
          if (col >= start && col <= start + m[0].length - 1) { body = m[1]; break; }
        }
        if (body === undefined) return ctx.notify('光标不在 [[链接]] 上');
        let name = body.split('|')[0].split('#')[0].trim();
        if (!name) return ctx.notify('链接是空的');
        if (!/\.[^/\\]+$/.test(name)) name += '.md';
        const base = at.path.slice(0, at.path.lastIndexOf('/')) || '/';
        const target = `${base}/${name}`;
        const stat = await ctx.request('editor', 'read', { machine: at.machine, path: target }) as { missing?: boolean; reason?: string };
        if (stat.reason) return ctx.notify(stat.reason);
        if (stat.missing) {
          // editor 的 write 只写已存在的文件，创建走 shell
          const made = await ctx.exec(at.machine, 'mkdir', ['-p', target.slice(0, target.lastIndexOf('/'))]);
          if (made.code !== 0) return ctx.notify(made.stderr.trim());
          const touched = await ctx.exec(at.machine, 'touch', [target]);
          if (touched.code !== 0) return ctx.notify(touched.stderr.trim());
        }
        const resolved = await ctx.request('editor', 'resolve', { machine: at.machine, path: target, base }) as { path: string };
        await ctx.publish('onclick', { type: 'file', machine: at.machine, path: resolved.path });
      } catch (e) {
        ctx.notify(e instanceof Error ? e.message : String(e));
      }
    },
    // 把当前工作区拆成独立窗口。
    'window.detach': async (ctx) => {
      const at = await front(ctx);
      if (!at) return ctx.notify('前面没有工作区');
      const row = (await ctx.workspaces()).find((item) => item.id === at.id);
      await ctx.createWindow({ workspaceId: at.id, title: row?.label });
    },
    // 复制当前工作区开在新窗口：新工作区排它后面、同组，原窗口仍停在当前工作区。
    'window.newWorkspace': async (ctx) => {
      const at = await front(ctx);
      if (!at) return ctx.notify('前面没有工作区');
      const created = await ctx.request('terminal-agent', 'workspace-create', {
        key: at.machine.id, cwd: at.cwd, type: at.type, after: at.id,
      }) as { id: string };
      await ctx.request('terminal-agent', 'workspace-select', { id: at.id });
      const row = (await ctx.workspaces()).find((item) => item.id === created.id);
      await ctx.createWindow({ workspaceId: created.id, title: row?.label });
    },
    // 关闭当前窗口及其工作区。
    'window.closeWorkspace': async (ctx) => {
      const at = await front(ctx);
      if (!at) return ctx.notify('前面没有工作区');
      await ctx.request('terminal-agent', 'workspace-close', { id: at.id });
      ctx.closeWindow();
    },
    'window.toggleMain': ({ toggleMain }) => toggleMain(),
    'window.toggleSidebar': ({ toggleSidebar }) => toggleSidebar(),
    'window.close': ({ closeWindow }) => closeWindow(),
  },
} satisfies Config;
