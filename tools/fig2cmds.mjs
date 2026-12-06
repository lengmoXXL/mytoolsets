#!/usr/bin/env node
// 从 @withfig/autocomplete 的 spec 生成「命令」方案的词库 cmds.fig.txt，只取静态部分：子命令、选项、位置参数。
// 不带 --specs 时用 npm pack 下载固定版本；generators、loadSpec、generateSpec 这类动态部分不转换。

import { execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { pathToFileURL } from "node:url";

const USAGE = "用法: node tools/fig2cmds.mjs [--specs DIR] <命令>...";
const VERSION = "2.692.3";
const NOTE_MAX = 60;
const OUT = path.join(import.meta.dirname, "..", "configs", "rime", "cmds.fig.txt");

const isFn = (v) => typeof v === "function";
const list = (v) => (v === undefined || v === null ? [] : Array.isArray(v) ? v : [v]);

// 词库的字面量 token：不含空白、冒号、尖括号和别名分隔符
function literal(name) {
  return typeof name === "string" && name !== "" && !/[\s:|<>]/.test(name);
}

// 选项名：以 - 开头，且不含词库语法用到的字符
function optionName(name) {
  return literal(name) && name.startsWith("-") && name.length > 1 && !/[={}!*^?]/.test(name);
}

// 占位符名字取 Fig 参数名的第一个词，如 "commit or file" -> <commit>
function placeholder(name, variadic) {
  const word = String(name ?? "").toLowerCase().split(/[^a-z0-9_]+/).filter(Boolean)[0] ?? "";
  return `<${/^[a-z_]/.test(word) ? word : "arg"}${variadic ? "..." : ""}>`;
}

// 注释不能含冒号（冒号分隔路径和注释），过长会撑宽候选框
function note(text) {
  const clean = String(text ?? "").replace(/\s+/g, " ").replace(/:/g, " -").trim();
  if (!clean) return "";
  return clean.length > NOTE_MAX ? `${clean.slice(0, NOTE_MAX - 3).trimEnd()}...` : clean;
}

function line(pathText, description) {
  const text = note(description);
  return text ? `${pathText}:${text}` : pathText;
}

// 参数链：每个参数一个槽位；joiner 是槽位之间的分隔符（位置参数用空格，选项的值用 =）
// 选项的值可省略时在槽位后加 ?；位置参数没有这个标记
function emitArgs(base, args, out, joiner) {
  const chain = [];
  for (const arg of args) {
    if (!arg || isFn(arg)) continue;
    const optional = joiner === "=" && arg.isOptional ? "?" : "";
    for (const suggestion of list(arg.suggestions)) {
      if (isFn(suggestion)) continue;
      const name = typeof suggestion === "string" ? suggestion : suggestion.name;
      if (!literal(name) || optionName(name)) continue;
      const description = typeof suggestion === "string" ? "" : suggestion.description;
      out.push(line(`${base}${joiner}${[...chain, name + optional].join(joiner)}`, description));
    }
    chain.push(placeholder(arg.name, joiner === " " && arg.isVariadic) + optional);
    out.push(line(`${base}${joiner}${chain.join(joiner)}`, arg.description));
  }
}

function emitOption(tokens, option, out) {
  if (!option || isFn(option) || option.hidden) return;
  const names = list(option.name).filter(optionName);
  if (!names.length) return;
  let token = names.join("|");
  if (option.isRepeatable) token += "*";
  if (option.isPersistent) token += "^";
  const exclusive = list(option.exclusiveOn).filter(optionName);
  if (exclusive.length) token += `!{${exclusive.join(",")}}`;
  out.push(line([...tokens, token].join(" "), option.description));
  emitArgs([...tokens, token].join(" "), list(option.args), out, "=");
}

function emitSpec(tokens, spec, out) {
  if (!spec || isFn(spec) || spec.hidden) return;
  for (const sub of list(spec.subcommands)) {
    if (!sub || isFn(sub) || sub.hidden) continue;
    const names = list(sub.name).filter((name) => literal(name) && !name.startsWith("-"));
    if (!names.length) continue;
    out.push(line([...tokens, names.join("|")].join(" "), sub.description));
    emitSpec([...tokens, names[0]], sub, out);
  }
  for (const option of list(spec.options)) emitOption(tokens, option, out);
  emitArgs(tokens.join(" "), list(spec.args), out, " ");
}

function fetchBuild() {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "fig-specs-"));
  try {
    execFileSync("npm", ["pack", `@withfig/autocomplete@${VERSION}`, "--pack-destination", dir], { stdio: "ignore" });
    const tgz = fs.readdirSync(dir).find((name) => name.endsWith(".tgz"));
    execFileSync("tar", ["-xzf", path.join(dir, tgz), "-C", dir]);
    return { dir, build: path.join(dir, "package", "build") };
  } catch (error) {
    fs.rmSync(dir, { recursive: true, force: true });
    throw error;
  }
}

async function main() {
  let specs = null;
  const commands = [];
  const argv = process.argv.slice(2);
  for (let i = 0; i < argv.length; i++) {
    if (argv[i] === "--specs") specs = argv[++i];
    else commands.push(argv[i]);
  }
  if (!commands.length) {
    console.error(USAGE);
    process.exit(2);
  }
  const fetched = specs ? null : fetchBuild();
  const build = specs ?? fetched.build;
  const out = [];
  try {
    for (const command of commands) {
      const file = path.join(build, `${command}.js`);
      if (!fs.existsSync(file)) {
        console.error(`跳过 ${command}: 上游没有这个 spec`);
        continue;
      }
      const spec = (await import(pathToFileURL(file).href)).default;
      const before = out.length;
      emitSpec([command], spec, out);
      console.error(`${command}: ${out.length - before} 行`);
    }
  } finally {
    if (fetched) fs.rmSync(fetched.dir, { recursive: true, force: true });
  }
  const header = [
    "# 由 tools/fig2cmds.mjs 生成，请勿手改",
    `# 来源: @withfig/autocomplete ${VERSION} (github.com/withfig/autocomplete)，MIT License，Copyright (c) 2021 Hercules Labs Inc. (Fig)`,
    `# 命令: ${commands.join(" ")}`,
  ];
  fs.writeFileSync(OUT, `${header.concat(out).join("\n")}\n`);
  console.error(`已写入 ${OUT}，共 ${out.length} 行`);
}

await main();
