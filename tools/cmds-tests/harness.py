#!/usr/bin/env python3
"""无 GUI 的 librime 测试夹具：加载 Squirrel 自带的 librime + librime-lua，在临时用户目录里跑 cmds 方案。

符号名按 Squirrel 1.1.2 自带的 librime 1.16.0；Squirrel 升级后符号可能变化。
"""
import atexit
import ctypes
import os
import shutil
import tempfile
from ctypes import POINTER, Structure, byref, c_char_p, c_int, c_ulong, c_void_p
from pathlib import Path

APP = "/Library/Input Methods/Squirrel.app/Contents"
LIB = f"{APP}/Frameworks/librime.1.dylib"
LUA = f"{APP}/Frameworks/rime-plugins/librime-lua.dylib"
REPO = str(Path(__file__).resolve().parents[2])
LIVE = os.path.expanduser("~/Library/Rime")


class RimeTraits(Structure):
    _fields_ = [
        ("data_size", c_int),
        ("shared_data_dir", c_char_p),
        ("user_data_dir", c_char_p),
        ("distribution_name", c_char_p),
        ("distribution_code_name", c_char_p),
        ("distribution_version", c_char_p),
        ("app_name", c_char_p),
        ("modules", POINTER(c_char_p)),
        ("min_log_level", c_int),
        ("log_dir", c_char_p),
        ("prebuilt_data_dir", c_char_p),
        ("staging_dir", c_char_p),
    ]


class RimeComposition(Structure):
    _fields_ = [
        ("length", c_int),
        ("cursor_pos", c_int),
        ("sel_start", c_int),
        ("sel_end", c_int),
        ("preedit", c_char_p),
    ]


class RimeCandidate(Structure):
    _fields_ = [("text", c_char_p), ("comment", c_char_p), ("reserved", c_void_p)]


class RimeMenu(Structure):
    _fields_ = [
        ("page_size", c_int),
        ("page_no", c_int),
        ("is_last_page", c_int),
        ("highlighted_candidate_index", c_int),
        ("num_candidates", c_int),
        ("candidates", POINTER(RimeCandidate)),
        ("select_keys", c_char_p),
    ]


class RimeCommit(Structure):
    _fields_ = [("data_size", c_int), ("text", c_char_p)]


class RimeContext(Structure):
    _fields_ = [
        ("data_size", c_int),
        ("composition", RimeComposition),
        ("menu", RimeMenu),
        ("commit_text_preview", c_char_p),
        ("select_labels", POINTER(c_char_p)),
    ]


def make_user_dir(extra=None):
    """临时用户目录：仓库配置 + 真实 build 产物；extra 是 {相对路径: 文本} 的覆盖。"""
    if not os.path.isdir(f"{LIVE}/build"):
        raise SystemExit(f"找不到 {LIVE}/build，先运行 ./install/rime.sh")
    d = tempfile.mkdtemp(prefix="cmds-harness-")
    atexit.register(shutil.rmtree, d, ignore_errors=True)
    shutil.copytree(f"{LIVE}/build", f"{d}/build")
    for name in ("default.custom.yaml", "cmds.schema.yaml"):
        shutil.copy(f"{REPO}/configs/rime/{name}", d)
    os.makedirs(f"{d}/lua")
    for name in ("cmds.lua", "cmds_processor.lua"):
        shutil.copy(f"{REPO}/configs/rime/lua/{name}", f"{d}/lua/{name}")
    for rel, text in (extra or {}).items():
        path = os.path.join(d, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
    return d


class Rime:
    def __init__(self, user_dir):
        self.rime = ctypes.CDLL(LIB)
        lua = ctypes.CDLL(LUA)
        lua._Z23rime_require_module_luav()
        r = self.rime
        r._Z9RimeSetupP13rime_traits_t.argtypes = [POINTER(RimeTraits)]
        r._Z14RimeInitializeP13rime_traits_t.argtypes = [POINTER(RimeTraits)]
        r._Z20RimeStartMaintenancei.argtypes = [c_int]
        # 会话 id 是指针宽度，ctypes 默认的 c_int 会截断
        r._Z17RimeCreateSessionv.restype = c_ulong
        r._Z16RimeSelectSchemamPKc.argtypes = [c_ulong, c_char_p]
        r._Z14RimeProcessKeymii.argtypes = [c_ulong, c_int, c_int]
        r._Z14RimeGetContextmP14rime_context_t.argtypes = [c_ulong, POINTER(RimeContext)]
        r._Z15RimeFreeContextP14rime_context_t.argtypes = [POINTER(RimeContext)]
        r._Z13RimeGetCommitmP13rime_commit_t.argtypes = [c_ulong, POINTER(RimeCommit)]
        r._Z14RimeFreeCommitP13rime_commit_t.argtypes = [POINTER(RimeCommit)]
        modules = (c_char_p * 3)(b"default", b"lua", None)
        traits = RimeTraits()
        traits.data_size = ctypes.sizeof(RimeTraits)
        traits.shared_data_dir = LIVE.encode()
        traits.user_data_dir = user_dir.encode()
        traits.app_name = b"rime.cmds-harness"
        traits.modules = modules
        traits.min_log_level = 3
        traits.log_dir = b""
        traits.prebuilt_data_dir = f"{LIVE}/build".encode()
        traits.staging_dir = f"{user_dir}/build".encode()
        r._Z9RimeSetupP13rime_traits_t(byref(traits))
        r._Z14RimeInitializeP13rime_traits_t(byref(traits))
        self.session = r._Z17RimeCreateSessionv()

    def deploy(self):
        """把用户目录里的配置重新编译进 build（改 default.custom.yaml、schema 后需要）。"""
        self.rime._Z20RimeStartMaintenancei(0)
        self.rime._Z25RimeJoinMaintenanceThreadv()

    def select(self, schema):
        assert self.rime._Z16RimeSelectSchemamPKc(self.session, schema.encode()), schema

    def key(self, code, mask=0):
        return bool(self.rime._Z14RimeProcessKeymii(self.session, code, mask))

    def type(self, text):
        for ch in text:
            self.key(ord(ch))

    def context(self):
        ctx = RimeContext()
        ctx.data_size = ctypes.sizeof(RimeContext)
        assert self.rime._Z14RimeGetContextmP14rime_context_t(self.session, byref(ctx))
        preedit = (ctx.composition.preedit or b"").decode()
        cands = []
        for i in range(ctx.menu.num_candidates):
            c = ctx.menu.candidates[i]
            cands.append(((c.text or b"").decode(), (c.comment or b"").decode()))
        self.rime._Z15RimeFreeContextP14rime_context_t(byref(ctx))
        return {"preedit": preedit, "candidates": cands}

    def commit(self):
        c = RimeCommit()
        c.data_size = ctypes.sizeof(RimeCommit)
        # 无待提交内容时返回 False（例如空输入上按回车），不是错误
        if not self.rime._Z13RimeGetCommitmP13rime_commit_t(self.session, byref(c)):
            return ""
        text = (c.text or b"").decode()
        self.rime._Z14RimeFreeCommitP13rime_commit_t(byref(c))
        return text
