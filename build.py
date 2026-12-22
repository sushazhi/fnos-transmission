#!/usr/bin/env python3
"""
build.py - Transmission for fnOS 统一打包脚本（跨平台，替代 build.ps1）

用法:
    python build.py [--app-version 4.1.5] [--transmission-version 4.1.4] [--arch arm64|amd64]
    python build.py --seedark-src ../SeedArk             # 从本地 SeedArk 源码构建 WebUI
    python build.py --seedark-src ../SeedArk --skip-frontend   # 复用已构建的前端产物
    python build.py --pnpm /path/to/pnpm.mjs             # pnpm 不在 PATH 时显式指定
    python build.py --list-versions

特性:
    - 自动检测操作系统 (Windows/Linux)，选择对应的 fnpack 构建工具
    - 参数与 build.ps1 兼容
    - WebUI (SeedArk) 默认从本地 ../SeedArk 源码构建（需 Go + pnpm 11+）；无源码时回退为
      从 sushazhi/SeedArk 最新 release 下载；--seedark-release 可强制走 release 下载
    - 也可用 --seedark-src 指定其他源码目录，或 --webui-binary 指定预编译二进制
"""
import argparse
import datetime
import glob
import gzip
import hashlib
import io
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import urllib.request

PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
BUILD_DIR = os.path.join(PROJECT_DIR, ".local-build")
MANIFEST_FILE = os.path.join(PROJECT_DIR, "manifest")

# 官方 fnpack 下载前缀，完整文件名为 fnpack-<版本>-<平台>-<架构>
FNPACK_BASE = "https://static2.fnnas.com/fnpack/fnpack"

# fnpack 版本策略（官方 1.3.4，2026-12-03 发布）：
#   1.3.x 起打包默认对 .fpk 签名：没导入开发者证书时 build 直接失败，必须 --nosign
#   （见 fnpack_build_flags）；1.2.3 没有签名功能。
#   1.3.3 的 Windows 版打包收尾会 sync 一个只读句柄（Windows FlushFileBuffers 对只读
#   句柄一律 ERROR_ACCESS_DENIED），必然报 `Compress ...: sync ...: Access is denied`；
#   1.3.4 已修复，Windows/Linux/macOS 均可正常打包（已实测）。
#   1.3.x 的版本校验只接受 x.y.z / x.y.z-<整数>。fnOS 侧实测的版本比较规则是：
#   先比前三段数值，前三段相同再比 `-N`（N 默认 0）——即 4.1.5-2 > 4.1.5-1，
#   但 4.1.4-x 永远小于历史遗留的 4.1.4.1.9（前三段更小）。因此发版用 4.1.5-1 起步，
#   之后只递增 -N，既能被识别为升级、又能正常签名（不需要打包后改写）。
#   多段版本（4.1.4.1.10）仍支持，但要走「打包后回写」，只能出未签名包。
#   需要回退旧版 fnpack 时设环境变量 FNPACK_VERSION（如 FNPACK_VERSION=1.2.3）。
FNPACK_VERSION_DEFAULT = "1.3.4"
TRANSMISSION_RELEASES_URL = "https://api.github.com/repos/transmission/transmission/releases"
GITHUB_RELEASES_URL = "https://github.com/sushazhi/fnos-transmission/releases/download"
# 本仓库自己的 release API：musl daemon 资产（含 GitHub 计算的 size/digest）发布在这里，
# 不能拿上游 transmission/transmission 的 release 元数据来校验（那边是源码/安装包，且 tag 不带 v）
SELF_RELEASES_API_URL = "https://api.github.com/repos/sushazhi/fnos-transmission/releases"

# SeedArk（Transmission/qBittorrent 管理面板，Go+React 单二进制，原名 trpanel）发布仓库
SEEDARK_RELEASES_URL = "https://api.github.com/repos/sushazhi/SeedArk/releases/latest"

# 加速源与下载实现统一在 tools/gh_mirror.py（地址、顺序、校验、分片下载都只有一份），
# 这里只做适配：以前 build.py / gateway-proxy.py / SeedArk update.go / CI 各自维护
# 一份代理地址，改一处漏一处就会「构建能下、应用内更新不能下」。
sys.path.insert(0, os.path.join(PROJECT_DIR, "tools"))
import gh_mirror  # noqa: E402



_ANSI_COLORS = {"cyan": "96", "green": "92", "yellow": "93", "red": "91", "gray": "90"}

# 日志里会带子进程输出的尾部（可能含 UTF-8 替换字符），Windows 控制台默认 GBK
# 编码时 sys.stdout.write 会直接抛 UnicodeEncodeError 把构建打断，这里放宽为替换输出
try:
    sys.stdout.reconfigure(errors="replace")
except Exception:
    pass

def log(msg, color="cyan"):
    # TTY 下输出 ANSI 颜色，重定向/管道下输出纯文本
    code = _ANSI_COLORS.get(color, "")
    if code and sys.stdout.isatty():
        sys.stdout.write(f"\033[{code}m{msg}\033[0m\n")
    else:
        sys.stdout.write(msg + "\n")
    sys.stdout.flush()


# 官方 fnpack 支持的平台映射（实测，参考 https://developer.fnnas.com/docs/cli/fnpack/）
#   Windows  : windows-amd64
#   Linux    : linux-amd64 / linux-arm
#   macOS    : darwin-amd64 / darwin-arm64
# 注意：Linux arm64 的官方文件名是 "linux-arm"（非 linux-arm64），已实测验证
def get_platform():
    """返回 'windows' / 'linux' / 'darwin'（macOS）。"""
    s = platform.system().lower()
    if s.startswith("win"):
        return "windows"
    if s.startswith("darwin"):
        return "darwin"
    return "linux"


def get_platform_arch():
    """返回当前机器的 CPU 架构标识（amd64 / arm64）。"""
    m = platform.machine().lower()
    if m in ("aarch64", "arm64", "armv8l", "arm"):
        return "arm64"
    return "amd64"


def get_fnpack_version():
    """返回要使用的 fnpack 版本，FNPACK_VERSION 环境变量优先。"""
    override = os.environ.get("FNPACK_VERSION", "").strip()
    if override:
        return override
    return FNPACK_VERSION_DEFAULT


def get_fnpack_url():
    """根据开发机平台与 fnpack 版本返回下载地址，覆盖 Windows/Linux/macOS。

    注意：构建工具 fnpack 必须用【当前开发机】的平台，而非目标应用平台，
    因此这里用 get_platform() + get_platform_arch() 自动检测开发机。
    """
    plat = get_platform()
    if plat == "windows":
        fnpack_arch = "amd64"
    elif plat == "darwin":
        # macOS Apple Silicon 用 arm64，Intel 用 amd64
        fnpack_arch = get_platform_arch()
    else:  # linux
        # Linux arm64 官方文件名为 linux-arm
        fnpack_arch = "arm" if get_platform_arch() == "arm64" else "amd64"
    return f"{FNPACK_BASE}-{get_fnpack_version()}-{plat}-{fnpack_arch}"


def download_proxy(url, out_file, description, proxy=True, expected_sha256="",
                   expected_size=0, kind="fpk", mirrors=None):
    """下载 url 到 out_file（先直连，直连超时/不通才走加速源）。

    proxy=True （默认，GitHub 资源）：直连优先；直连探测超时（4s）、返回错误页或
                明显龟速时自动改走加速源。顺序与降级策略全在 tools/gh_mirror.py。
    proxy=False（非 GitHub 主机，如 static2.fnnas.com）：只直连，
                因为 GitHub 加速源只代理 GitHub 域名，套上前缀必然失败。
    下载后统一做 大小 / 魔数 / SHA-256 校验：加速链路上「下完」不等于「下对」。
    """
    if not proxy:
        return _direct_download(url, out_file, description)
    ok, err = gh_mirror.download_parallel(
        url, out_file, mirrors=mirrors, description=description,
        expected_sha256=expected_sha256, expected_size=expected_size,
        user_agent="fnos-transmission-build", log=log, kind=kind,
    )
    if not ok:
        log(f"  ERROR: Failed to download {description}: {err}", "red")
    return ok


def _direct_download(url, out_file, description):
    """非 GitHub 主机（官方静态站）直连下载，不走加速源。"""
    for attempt in (1, 2):
        try:
            if os.path.exists(out_file):
                os.remove(out_file)
            log(f"    Trying {url[:78]}...", "gray")
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=180) as resp:
                data = resp.read()
            if data:
                with open(out_file, "wb") as f:
                    f.write(data)
                log(f"  Downloaded {description}", "green")
                return True
        except Exception as e:
            log(f"    fail: {str(e)[:60]}", "red")
    if os.path.exists(out_file):
        os.remove(out_file)
    log(f"  ERROR: Failed to download {description}", "red")
    return False


def fetch_json(url):
    """拉取 GitHub API JSON。"""
    req = urllib.request.Request(url, headers={"User-Agent": "build.py"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))



def _digest_hex(raw):
    """GitHub 资产 digest（形如 "sha256:<hex>"）-> 小写 hex；不可用时返回空串。"""
    raw = (raw or "").strip()
    algo, _, hexsum = raw.partition(":")
    hexsum = hexsum.strip().lower()
    if algo.lower() != "sha256" or len(hexsum) != 64:
        return ""
    try:
        bytes.fromhex(hexsum)
    except ValueError:
        return ""
    return hexsum


def read_manifest_key(key):
    """读取 manifest 里的单行 key = value，读不到返回空串。"""
    with open(MANIFEST_FILE, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            if k.strip() == key:
                return v.strip()
    return ""


def read_manifest_version():
    return read_manifest_key("version")


def package_file_stem():
    """产物文件名的前缀：取 manifest 的 appname（= 应用唯一标识）。

    应用中心**按包名匹配**：上传的文件名必须与包内 appname 一致，否则报
    「安装文件不属于当前应用，请上传包名一致的文件」。display_name 只是界面显示名，
    不能用来命名产物。空格 / 路径分隔符等非法字符替换成 "-"。
    """
    name = read_manifest_key("appname") or "transmission"
    stem = re.sub(r'[\\/:*?"<>|\s]+', "-", name).strip("-")
    return stem or "transmission"


def parse_verify_flags(argv):
    """--verify 模式：`build.py --verify <fpk> [<fpk> ...]`，打印包内签名与校验和状态。

    上架前自检用：应用中心若以「签名/结构」为由解析失败，先跑这个确认是哪一层不对。
    """
    fpk_paths = [a for a in argv if not a.startswith("-")]
    if not fpk_paths:
        log("用法: build.py --verify <package.fpk> [<package.fpk> ...]", "red")
        return 2
    failed = 0
    for path in fpk_paths:
        ok, lines = verify_fpk(path)
        log(f"{path}", "cyan")
        for line in lines:
            log(f"  {line}", "green" if ok else "red")
        if not ok:
            failed = 1
    return failed


# 签名包里 fnpack 一定会写入的 META-INF 成员
SIGNED_MEMBERS = ("META-INF/checksums.json", "META-INF/developer.crt", "META-INF/signature.json")


def _fpk_binary_arch(app_tgz_bytes):
    """从 app.tgz 内 app/bin/* 的 ELF 头判断架构，返回 'amd64' / 'arm64' / ''。

    ELF e_machine：0x3E = x86-64，0xB7 = aarch64。
    """
    try:
        with tarfile.open(fileobj=io.BytesIO(app_tgz_bytes), mode="r:gz") as a:
            for m in a.getmembers():
                if not m.isreg() or not m.name.startswith("app/bin/"):
                    continue
                head = a.extractfile(m).read(20)
                if head[:4] != b"\x7fELF" or len(head) < 20:
                    continue
                machine = int.from_bytes(head[18:20], "little")
                if machine == 0x3E:
                    return "amd64"
                if machine == 0xB7:
                    return "arm64"
    except Exception:
        return ""
    return ""


def verify_fpk(path):
    """检查 .fpk 的结构、manifest.checksum 与包内签名，返回 (ok, 逐行结论)。"""
    lines = []
    if not os.path.isfile(path):
        return False, [f"文件不存在: {path}"]
    try:
        with gzip.open(path, "rb") as f:
            raw = f.read()
        with tarfile.open(fileobj=io.BytesIO(raw), mode="r:") as t:
            names = set(t.getnames())
            if "manifest" not in names or "app.tgz" not in names:
                return False, ["包结构不完整：缺少 manifest 或 app.tgz"]
            man = t.extractfile("manifest").read().decode("utf-8")
            app_bytes = t.extractfile("app.tgz").read()
            meta = {n: t.extractfile(n).read() for n in SIGNED_MEMBERS if n in names}
    except Exception as e:
        return False, [f"解包失败（不是有效的 fpk）: {e}"]

    ver = re.search(r"(?m)^version\s*=\s*(.*)$", man)
    ck = re.search(r"(?m)^checksum\s*=\s*(\S+)", man)
    name = re.search(r"(?m)^display_name\s*=\s*(.*)$", man)
    plat = re.search(r"(?m)^platform\s*=\s*(.*)$", man)
    lines.append(f"version      = {ver.group(1).strip() if ver else '(缺失)'}")
    lines.append(f"display_name = {name.group(1).strip() if name else '(缺失)'}")
    plat_val = plat.group(1).strip() if plat else ""
    lines.append(f"platform     = {plat_val or '(缺失)'}")
    size_mb = os.path.getsize(path) / 1024 / 1024
    lines.append(f"size         = {size_mb:.1f} MiB")

    ok = True

    # platform 必须与包内二进制架构一致：审核会按此判断可安装性
    pkg_arch = _fpk_binary_arch(app_bytes)
    if pkg_arch:
        want = {"amd64": "x86", "arm64": "arm"}[pkg_arch]
        if plat_val == want:
            lines.append(f"platform 与二进制架构一致：{plat_val}（{pkg_arch}）")
        elif plat_val == "all":
            lines.append(f"platform = all，但包内含 {pkg_arch} 二进制 —— 审核会判为不通过，应写 {want}")
            ok = False
        else:
            lines.append(f"platform = {plat_val or '(缺失)'}，但包内是 {pkg_arch} 二进制 —— 应为 {want}")
            ok = False
    if ck:
        match = hashlib.md5(app_bytes).hexdigest() == ck.group(1)
        lines.append(f"checksum match: {match}")
        ok = ok and match
    else:
        lines.append("checksum     = (缺失)")
        ok = False

    missing = [n for n in SIGNED_MEMBERS if n not in meta]
    if missing:
        lines.append(f"未签名：缺少 {', '.join(missing)}（--nosign 产物，不能上架）")
        ok = False
    else:
        lines.append("签名文件齐全：META-INF/checksums.json + developer.crt + signature.json")
        try:
            sig = json.loads(meta["META-INF/signature.json"].decode("utf-8"))
        except Exception:
            sig = {}
        fp = ""
        for key in ("certificate_sha256", "cert_sha256", "fingerprint", "sha256", "certFingerprint"):
            if isinstance(sig.get(key), str):
                fp = sig[key].strip()
                break
        lines.append(f"signature.certificate_sha256 = {fp or '(未在 signature.json 中列出，以 fnpack cert status 为准)'}")
        lines.append("提示：将该指纹与 `fnpack cert status` 的 SHA256 指纹逐段比对")
    return ok, lines


# 版本号形态：
#   三段 x.y.z（fnpack 1.3.x 推荐，可签名）
#   多段 x.y.z[.w...]（fnOS 认、但 fnpack 1.3.x 会拒绝，只能 1.2.x 打包且不能签名）
#   带 -N 的 x.y.z-N（fnpack 认，但 fnOS 不当作 x.y.z.w 的升级）
APP_VERSION_RE = re.compile(r"^(\d+\.\d+\.\d+)((?:\.\d+)+)?(?:-(\d+))?$")


def split_app_version(app_version):
    """把应用版本拆成 (前 3 段, 多段后缀, -N 修订号)，格式不合法返回 None。

    例：4.1.5 -> ("4.1.5", "", 0)；4.1.4.1.10 -> ("4.1.4", ".1.10", 0)；4.1.4-2 -> ("4.1.4", "", 2)。
    """
    m = APP_VERSION_RE.match((app_version or "").strip())
    if not m:
        return None
    return m.group(1), (m.group(2) or ""), int(m.group(3) or 0)


# fnpack 1.3.x 接受的版本形态：x.y.z 或 x.y.z-<整数>
FNPACK_VERSION_RE = re.compile(r"^\d+\.\d+\.\d+(?:-\d+)?$")


def fnpack_manifest_version(app_version):
    """返回 (交给 fnpack 的 manifest.version, 是否需要打包后写回完整版本)。

    fnpack 1.3.4 的版本校验只接受 `x.y.z[-r]`，四/五段版本（4.1.4.1.10）会被直接拒绝：
        Error: Packing failed. Invalid version "4.1.4.1.10"
    而 fnOS 应用中心本身认多段版本号（实测 canUpgrade 正常）。
    折中做法（与 sushazhi/fnos-mihomo 一致）：交给 fnpack 的 manifest 写前三段，
    打包成功后再把**完整版本**写回包内 manifest（见 rewrite_fpk_version）。
    """
    v = (app_version or "").strip()
    if FNPACK_VERSION_RE.match(v):
        return v, False
    m = re.match(r"^(\d+\.\d+\.\d+)((?:\.\d+)+)$", v)
    if m:
        return m.group(1), True
    return None, False


def rewrite_fpk_version(fpk_path, full_version, log=log):
    """把 .fpk 内 manifest 的 version 改写成完整版本（fnpack 只收三段）。

    只替换 manifest 这一项，不动 app.tgz —— 因此 manifest 里的 checksum（app.tgz 的 md5）
    仍然有效；重打包时保留各成员的模式/时间戳。返回 (ok, error)。
    """
    with gzip.open(fpk_path, "rb") as f:
        raw = f.read()
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:") as t:
        members = t.getmembers()
        man = next((m for m in members if m.name == "manifest"), None)
        if man is None:
            return False, "fpk 内没有 manifest"
        text = t.extractfile(man).read().decode("utf-8")
        new_text = re.sub(r"(?m)^version\s*=\s*.*$", "version = %s" % full_version, text, count=1)
        if new_text == text:
            return True, ""

        out = io.BytesIO()
        with tarfile.open(fileobj=out, mode="w", format=tarfile.USTAR_FORMAT) as dst:
            for m in members:
                data = t.extractfile(m).read() if m.isreg() else None
                if m.name == "manifest":
                    data = new_text.encode("utf-8")
                nt = tarfile.TarInfo(m.name)
                nt.type = m.type
                nt.mode = m.mode
                nt.mtime = m.mtime
                nt.uid, nt.gid = m.uid, m.gid
                nt.uname, nt.gname = m.uname, m.gname
                nt.linkname = m.linkname
                nt.size = len(data) if data is not None else 0
                dst.addfile(nt, io.BytesIO(data) if data is not None else None)
        payload = out.getvalue()

    with gzip.open(fpk_path, "wb") as f:
        f.write(payload)

    # 自检：版本与 checksum 必须自洽
    with gzip.open(fpk_path, "rb") as f:
        raw2 = f.read()
    with tarfile.open(fileobj=io.BytesIO(raw2), mode="r:") as t:
        got = t.extractfile("manifest").read().decode("utf-8")
        app_bytes = t.extractfile("app.tgz").read()
    got_ver = re.search(r"(?m)^version\s*=\s*(.*)$", got)
    got_ck = re.search(r"(?m)^checksum\s*=\s*(\S+)$", got)
    if not got_ver or got_ver.group(1).strip() != full_version:
        return False, "写回后 manifest.version 校验失败"
    if got_ck and hashlib.md5(app_bytes).hexdigest() != got_ck.group(1):
        return False, "manifest.checksum 与 app.tgz 不一致"
    return True, ""


def copy_tree(src, dst):
    if os.path.exists(src):
        if os.path.isdir(src):
            shutil.copytree(src, dst, dirs_exist_ok=True)
        else:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(src, dst)


def get_daemon_candidates(target_version, arch):
    # musl 静态产物为当前唯一 CI 规范（新命名带版本号，早期 release 无版本号）
    return [
        f"transmission-daemon-musl-{target_version}-{arch}",
        f"transmission-daemon-musl-{arch}",
    ]


def transmission_asset_meta(target_version):
    """取本仓库 release 的资产清单 -> {资产名: (size, sha256_hex)}；取不到返回空 dict。

    走加速源下载时唯一的完整性依据就是 GitHub 给的 digest（与 SeedArk 下载同一套判据）。
    拿不到清单（离线/限流）时返回空，调用方退回「ELF 魔数」这一层校验。
    """
    url = f"{SELF_RELEASES_API_URL}/tags/v{target_version}"
    try:
        data = fetch_json(url)
    except Exception as e:
        log(f"  提示：无法获取 release v{target_version} 的资产清单（{e}），本轮只做 ELF 魔数校验", "yellow")
        return {}
    out = {}
    for a in data.get("assets") or []:
        name = a.get("name") or ""
        if not name:
            continue
        out[name] = (int(a.get("size") or 0), _digest_hex(a.get("digest", "")))
    return out


def file_matches(path, size, sha256_hex):
    """缓存文件是否就是我们要的那份：有 SHA-256 就比摘要，否则有 size 就比大小。"""
    try:
        if sha256_hex:
            h = hashlib.sha256()
            with open(path, "rb") as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    h.update(chunk)
            return h.hexdigest() == sha256_hex
        if size:
            return os.path.getsize(path) == size
    except OSError:
        return False
    return True


def is_elf(path):
    """校验 ELF 魔数（\\x7fELF），防止代理返回的错误页/残缺文件被当成有效 daemon。"""
    try:
        with open(path, "rb") as f:
            return f.read(4) == b"\x7fELF"
    except OSError:
        return False


def download_seedark(arch, out_path):
    """从 sushazhi/SeedArk 最新 release 下载对应架构的 tar.gz 并解压出 seedark 二进制。

    产物命名：seedark-<tag>-linux-<arch>.tar.gz（tag 含 v 前缀），解压后为单个可执行文件 seedark。
    返回 (ok, error_message)。
    """
    try:
        rel = fetch_json(SEEDARK_RELEASES_URL)
    except Exception as e:
        return False, f"获取 SeedArk 最新 release 失败: {e}"
    tag = rel.get("tag_name", "")
    if not tag:
        return False, "SeedArk release 缺少 tag_name"
    asset_name = f"seedark-{tag}-linux-{arch}.tar.gz"
    asset_url = None
    asset_sha = ""
    asset_size = 0
    for a in rel.get("assets", []):
        if a.get("name") == asset_name:
            asset_url = a.get("browser_download_url")
            # GitHub 为每个资产算好了 sha256:<hex>；走第三方加速源时必须用它校验，
            # 否则「下完」只说明拿到了若干字节，不说明拿到的是对的文件。
            asset_sha = _digest_hex(a.get("digest", ""))
            asset_size = int(a.get("size") or 0)
            break
    if not asset_url:
        names = [a.get("name") for a in rel.get("assets", [])]
        return False, f"SeedArk release {tag} 中未找到 {asset_name}（可用: {names}）"

    tarball = os.path.join(BUILD_DIR, f"seedark-{tag}-linux-{arch}")
    valid_cache = False
    if os.path.exists(tarball) and os.path.getsize(tarball) > 0:
        ok, _reason = gh_mirror.verify_payload(tarball, asset_sha, asset_size, kind="none")
        valid_cache = ok
    if valid_cache:
        log(f"  Using cached tarball: {asset_name}", "green")
    else:
        log(f"  Downloading SeedArk {tag} ({asset_name})...", "gray")
        if not download_proxy(asset_url, tarball, asset_name, expected_sha256=asset_sha,
                              expected_size=asset_size, kind="none"):
            return False, f"下载 {asset_name} 失败"

    # 解压 tar.gz，取出 seedark 二进制
    extract_dir = os.path.join(BUILD_DIR, f"seedark-extract-{arch}")
    shutil.rmtree(extract_dir, ignore_errors=True)
    os.makedirs(extract_dir, exist_ok=True)
    try:
        import tarfile
        with tarfile.open(tarball, "r:gz") as tf:
            # Python 3.14+ 默认过滤 tar 归档，显式指定 data 过滤器以兼容旧版本
            try:
                tf.extractall(extract_dir, filter="data")
            except TypeError:
                tf.extractall(extract_dir)
    except Exception as e:
        return False, f"解压 {asset_name} 失败: {e}"

    # 在解压目录中定位 seedark 可执行文件
    found = None
    for root, _dirs, files in os.walk(extract_dir):
        for f in files:
            if f == "seedark":
                found = os.path.join(root, f)
                break
        if found:
            break
    if not found or not os.path.isfile(found) or os.path.getsize(found) == 0:
        return False, f"解压后未找到 seedark 可执行文件（{asset_name}）"
    shutil.copy2(found, out_path)
    log(f"  SeedArk {tag} extracted to {os.path.basename(out_path)}", "green")
    return True, ""


def _run_cmd(cmd, cwd=None, env=None):
    """运行子进程命令。Windows 下 pnpm 等是 .cmd 包装脚本，需经 shell 才能执行。"""
    if os.name == "nt" and str(cmd[0]).lower().endswith((".cmd", ".bat")):
        return subprocess.run(subprocess.list2cmdline(cmd), shell=True, cwd=cwd, env=env, capture_output=True)
    return subprocess.run(cmd, cwd=cwd, env=env, capture_output=True)


def _tail(proc, n=500):
    """截取子进程输出的末尾，便于在报错时展示关键日志。"""
    out = (proc.stdout or b"") + (proc.stderr or b"")
    return out.decode("utf-8", "replace")[-n:]


def find_pnpm(explicit=""):
    """定位 pnpm，返回可直接追加子命令的命令前缀（list）；找不到返回 None。

    开发机上 pnpm 常常不在 PATH 里（例如只有工具自带的 Node 运行时，node 也不在 PATH），
    这样 `shutil.which("pnpm")` 找不到、前端就从源码构建不了。按优先级找一个能用的：
      0) --pnpm / SEEDARK_PNPM 显式指定的 pnpm（可执行文件，或 pnpm.mjs / pnpm.cjs）
      1) PATH 上的 pnpm / pnpm.cmd / pnpm.exe
      2) node + 常见位置的 pnpm CLI（全局 npm 目录、corepack、工具自带运行时
         ~/.dsh/dsh-runtimes/*/dependencies/{node,pnpm}，该运行时自带自己的 node）
    """
    def usable(node_bin, cli):
        return bool(node_bin) and os.path.isfile(node_bin) and os.path.isfile(cli)

    explicit = (explicit or os.environ.get("SEEDARK_PNPM", "")).strip()
    node = shutil.which("node")
    if explicit:
        if not os.path.isfile(explicit):
            log(f"  WARN: 指定的 pnpm 不存在: {explicit}", "yellow")
            return None
        if explicit.lower().endswith((".js", ".cjs", ".mjs")):
            # pnpm 11 的 CLI 入口是 ESM（pnpm.mjs），必须经 node 执行
            return [node, explicit] if node else None
        return [explicit]

    for name in ("pnpm", "pnpm.cmd", "pnpm.exe", "pnpm.bat"):
        found = shutil.which(name)
        if found:
            return [found]

    appdata, progfiles = os.environ.get("APPDATA", ""), os.environ.get("ProgramFiles", "")
    pairs = []
    if appdata:
        pairs.append((node, os.path.join(appdata, "npm", "node_modules", "pnpm", "bin", "pnpm.cjs")))
    if progfiles:
        # corepack shim：node <corepack>/dist/pnpm.js
        pairs.append((node, os.path.join(progfiles, "nodejs", "node_modules", "corepack", "dist", "pnpm.js")))
    # 工具自带运行时（如 DSH：~/.dsh/dsh-runtimes/<runtime>/dependencies/{node,pnpm}）
    runtimes = os.path.join(os.path.expanduser("~"), ".dsh", "dsh-runtimes")
    if os.path.isdir(runtimes):
        for rt in sorted(os.listdir(runtimes)):
            deps = os.path.join(runtimes, rt, "dependencies")
            rt_node = next((p for p in (os.path.join(deps, "node", "bin", "node.exe"),
                                        os.path.join(deps, "node", "bin", "node"),
                                        os.path.join(deps, "node", "node.exe")) if os.path.isfile(p)), "")
            for cli in (os.path.join(deps, "pnpm", "bin", "pnpm.mjs"),
                        os.path.join(deps, "pnpm", "bin", "pnpm.cjs")):
                pairs.append((rt_node, cli))
    for node_bin, cli in pairs:
        if usable(node_bin, cli):
            return [node_bin, cli]
    return None


def _byte_copy(src, dst):
    """逐字节复制文件（不复制元数据）：fnpack 缓存副本出错时，重新落一份原始副本最可靠。"""
    with open(src, "rb") as f, open(dst, "wb") as out:
        shutil.copyfileobj(f, out, 1024 * 1024)


# `fnpack cert status` 里 Not After 行的形如 "Not After:  2027-12-03"，给到期前提醒留的余量
CERT_EXPIRY_WARN_DAYS = 30


def parse_cert_not_after(status_text):
    """从 `fnpack cert status` 的输出里取证书到期日，取不到返回 None。"""
    m = re.search(r"Not\s+After\s*:\s*(\d{4}-\d{2}-\d{2})", status_text or "", re.I)
    if not m:
        return None
    try:
        return datetime.date.fromisoformat(m.group(1))
    except ValueError:
        return None


def fnpack_build_flags(fnpack_path, force_nosign=False):
    """返回 `fnpack build` 需要的额外参数（主要是签名开关）。

    fnpack 1.3.x 起打包默认签名：本地没导入开发者证书（fnpack cert import）时
    build 会以 `Packing failed. Developer certificate is not configured.` 失败，
    此时退回 `--nosign` 产出未签名包（本地安装/自建分发可用；应用中心上架需正式签名）。
    1.2.x 没有签名功能，也不认 --nosign，因此返回空列表。

    force_nosign=True：多段版本号需要在打包后改写 manifest（签名会失效），
    所以不管有没有证书都必须 --nosign。
    """
    def _run(*args):
        try:
            proc = subprocess.run([fnpack_path, *args], capture_output=True, text=True, timeout=60)
            return ((proc.stdout or "") + (proc.stderr or "")).lower()
        except Exception:
            return ""

    # 用 --nosign 是否存在判断是否带签名功能（1.3.x 起才有）
    if "nosign" not in _run("build", "--help"):
        return []

    if force_nosign:
        log("  多段版本号需打包后改写 manifest → 使用 --nosign（不签名）", "yellow")
        return ["--nosign"]

    # 只有明确读到 "certificate is ready" 才会签名：没见过证书的机器就退回未签名包
    status = _run("cert", "status")
    if "certificate is ready" not in status:
        log("  未配置开发者证书（可用 fnpack cert import 导入）→ 使用 --nosign 生成未签名包", "yellow")
        return ["--nosign"]

    not_after = parse_cert_not_after(status)
    if not_after:
        days_left = (not_after - datetime.date.today()).days
        msg = f"  检测到开发者证书（有效期至 {not_after}，剩 {days_left} 天）→ 打包将签名"
        if days_left < 0:
            log(f"  开发者证书已于 {not_after} 过期 → fnpack 会拒绝签名，请到开发者中心重新申请证书", "red")
        elif days_left <= CERT_EXPIRY_WARN_DAYS:
            log(msg + "；证书即将到期，审核/安装可能失败，建议尽快续签", "yellow")
        else:
            log(msg, "green")
    else:
        log("  检测到开发者证书 → 打包将使用该证书签名", "green")
    return []


def run_fnpack(fnpack_path, build_dir, flags=(), log=log):
    """跑 fnpack 打包，并在临时目录 / 二进制副本出问题时自动换招重试。

    实测两类环境问题（都在 Windows 上复现过，报错都是 "Access is denied"）：
      1) `Create tmp dir <tmp>/fnpack.xxx: Access is denied` —— 进程默认临时目录不可用；
      2) `Copy pack ...: ... open <tmp>/.../ICON.PNG: Access is denied` —— 下了缓存很久的
         fnpack 二进制本身在某些宿主进程下写/读临时目录受限。
    对策依次为：① 原样跑一次；② 换到「打包目录之外」的独立临时目录；③ 再把 fnpack
    逐字节复制成新副本后重跑。②的临时目录必须在打包目录之外：fnpack 会把打包目录整体
    拷进临时目录，临时目录若落在打包目录内就会无限递归复制（实测能把磁盘塞满同名副本）。

    返回 (ok, error_text, fpk_path)；成功时 fpk_path 指向刚生成的包（名字跟随 appname）。
    """
    abs_build = os.path.abspath(build_dir)
    # 临时目录必须落在打包目录之外，否则 fnpack 会把临时目录自己拷进临时目录（无限递归）
    scratch = os.path.join(os.path.dirname(abs_build), ".fnpack-scratch")

    attempts = [
        ("默认临时目录", dict(os.environ), fnpack_path),
        ("独立临时目录", dict(os.environ), fnpack_path),
        ("fnpack 新副本", dict(os.environ), ""),
    ]

    err = ""
    for i, (label, env, exe) in enumerate(attempts, 1):
        if i == 2:
            os.makedirs(scratch, exist_ok=True)
            env["TEMP"] = env["TMP"] = env["TMPDIR"] = scratch
        if i == 3:
            os.makedirs(scratch, exist_ok=True)
            env["TEMP"] = env["TMP"] = env["TMPDIR"] = scratch
            exe = os.path.join(scratch, "fnpack-retry.exe" if os.name == "nt" else "fnpack-retry")
            _byte_copy(fnpack_path, exe)
            if os.name != "nt":
                os.chmod(exe, 0o755)

        # fnpack 1.3.4 的输出名跟随 manifest 的 appname（`cwd/<appname>.fpk`），
        # 不是写死的 transmission.fpk；换 appname 后若还按旧名找会误判为失败。
        # 打包前先记下目录里已有的 .fpk，打包后取「新增或刚被改写」的那一个。
        before = {n: (os.path.getsize(os.path.join(abs_build, n)),
                     os.path.getmtime(os.path.join(abs_build, n)))
                  for n in os.listdir(abs_build) if n.endswith(".fpk")}
        log(f"  Running fnpack build... [{i}/3 {label}]", "gray")
        old_cwd = os.getcwd()
        os.chdir(abs_build)
        try:
            proc = subprocess.run([exe, "build", *flags, "."], capture_output=True, env=env)
        finally:
            os.chdir(old_cwd)

        fpk_out = _newest_fpk(abs_build, before)
        rc = proc.returncode
        # 返回码与产物都要看：fnpack 失败时也可能留下一个非空的半成品 .fpk，
        # 只凭「目录里出现了新 .fpk」判成功，会把坏包改名成正式产物发出去。
        if rc == 0 and fpk_out and os.path.getsize(fpk_out) > 0:
            if i > 1:
                log(f"  fnpack 成功（第 {i} 次尝试：{label}）", "green")
            return True, "", fpk_out

        if fpk_out and os.path.getsize(fpk_out) > 0:
            err = f"fnpack 返回码 {rc}，但目录里出现了新 .fpk（疑似半成品）\n{_tail(proc, n=800)}"
        else:
            err = _tail(proc, n=800)
        log(f"    失败: {err.strip().splitlines()[-1][:200] if err.strip() else '无输出'}", "yellow")
        # 版本号格式不兼容属于确定性失败，重试只是白拷一遍打包目录，直接给出结论
        if "invalid version" in err.lower():
            log("    fnpack 1.3.x 只接受 x.y.z / x.y.z-<整数> 版本号，当前 manifest 版本号不兼容（详见 README）", "red")
            return False, err, ""
    return False, err, ""


def _newest_fpk(abs_build, before):
    """返回打包目录里本次 fnpack 产出（新增或大小/时间变化）的 .fpk 绝对路径，没有则空串。"""
    candidates = []
    for n in os.listdir(abs_build):
        if not n.endswith(".fpk"):
            continue
        full = os.path.join(abs_build, n)
        if not os.path.isfile(full) or os.path.getsize(full) == 0:
            continue
        stamp = (os.path.getsize(full), os.path.getmtime(full))
        if before.get(n) != stamp:
            candidates.append((os.path.getmtime(full), full))
    if not candidates:
        return ""
    return max(candidates)[1]


def build_seedark_from_src(src_dir, arch, out_path, skip_frontend=False, pnpm_cmd=None):
    """从本地 SeedArk 源码目录构建 linux seedark 二进制。

    流程与 SeedArk 官方 Dockerfile 一致：
      1) frontend: pnpm install --frozen-lockfile && pnpm build  -> frontend/dist
      2) 复制 frontend/dist -> backend/web/dist（Go 侧通过 //go:embed web/dist 内嵌）
      3) backend: CGO_ENABLED=0 GOOS=linux GOARCH=<arch> go build -trimpath ./cmd/server

    skip_frontend=True 时跳过第 1 步，复用 frontend/dist（优先）或 backend/web/dist 现有产物。
    返回 (ok, error_message)。
    """
    backend_dir = os.path.join(src_dir, "backend")
    frontend_dir = os.path.join(src_dir, "frontend")
    web_dist = os.path.join(backend_dir, "web", "dist")

    if not os.path.isfile(os.path.join(backend_dir, "cmd", "server", "main.go")):
        return False, f"在 {src_dir} 中未找到 backend/cmd/server/main.go（不是有效的 SeedArk 源码目录）"

    # ---- 前端（可选跳过，复用已构建产物）----
    if skip_frontend:
        src_dist = os.path.join(frontend_dir, "dist")
        if os.path.isdir(src_dist) and os.listdir(src_dist):
            shutil.rmtree(web_dist, ignore_errors=True)
            shutil.copytree(src_dist, web_dist)
            log("  Using existing frontend/dist (skipped pnpm build)", "green")
        elif os.path.isdir(web_dist) and os.listdir(web_dist):
            log("  Using existing backend/web/dist (skipped pnpm build)", "green")
        else:
            return False, "--skip-frontend 但未找到前端产物（frontend/dist 与 backend/web/dist 均为空或不存在）"
    else:
        pnpm_cmd = pnpm_cmd or find_pnpm()
        if not pnpm_cmd:
            return False, ("未找到 pnpm（SeedArk 前端需 pnpm 11+）。可用 --pnpm <路径> 或环境变量 "
                           "SEEDARK_PNPM 指定，也可用 --skip-frontend 复用已有前端产物")
        log(f"  Using pnpm: {' '.join(pnpm_cmd)}", "gray")
        env = dict(os.environ)
        env.setdefault("CI", "true")
        # pnpm 执行 package.json 脚本时会再起一层 shell（如 vite build），那层 shell 从 PATH 找 node；
        # 走「node + pnpm.mjs」自探测路径时 node 不在 PATH 上，必须把它的目录补进 PATH，
        # 否则脚本直接报 "'node' 不是内部或外部命令 / not found"（实测），前端就构建不出来。
        if os.path.basename(pnpm_cmd[0]).lower().startswith("node"):
            env["PATH"] = os.path.dirname(pnpm_cmd[0]) + os.pathsep + env.get("PATH", "")
        log("  Installing frontend deps (pnpm install --frozen-lockfile)...", "gray")
        proc = _run_cmd(pnpm_cmd + ["install", "--frozen-lockfile"], cwd=frontend_dir, env=env)
        if proc.returncode != 0:
            log("  --frozen-lockfile 失败，回退 pnpm install...", "gray")
            proc = _run_cmd(pnpm_cmd + ["install"], cwd=frontend_dir, env=env)
            if proc.returncode != 0:
                return False, "pnpm install 失败: " + _tail(proc)
        log("  Building frontend (pnpm build)...", "gray")
        proc = _run_cmd(pnpm_cmd + ["build"], cwd=frontend_dir, env=env)
        if proc.returncode != 0:
            return False, "pnpm build 失败: " + _tail(proc)
        src_dist = os.path.join(frontend_dir, "dist")
        if not (os.path.isdir(src_dist) and os.listdir(src_dist)):
            return False, f"前端构建未产出产物: {src_dist}"
        shutil.rmtree(web_dist, ignore_errors=True)
        shutil.copytree(src_dist, web_dist)
        log("  Frontend built into backend/web/dist", "green")

    # ---- 后端（Go 交叉编译，静态链接）----
    go_bin = shutil.which("go")
    if not go_bin:
        return False, "未找到 go 工具链"
    env = dict(os.environ)
    env["GOOS"] = "linux"
    env["GOARCH"] = arch
    env["CGO_ENABLED"] = "0"
    log(f"  Cross-compiling seedark (linux/{arch})...", "gray")
    proc = _run_cmd(
        [go_bin, "build", "-trimpath", "-ldflags", "-s -w", "-o", out_path, "./cmd/server"],
        cwd=backend_dir, env=env,
    )
    if not os.path.exists(out_path) or os.path.getsize(out_path) == 0:
        return False, "Go 编译失败: " + _tail(proc)
    return True, ""


def main():
    if "--verify" in sys.argv[1:]:
        sys.exit(parse_verify_flags(sys.argv[1:]))

    parser = argparse.ArgumentParser(description="Transmission for fnOS 统一打包脚本")
    parser.add_argument("--app-version", "-v", default="", help="应用版本号（默认读 manifest，覆盖输出文件名与包内 manifest 的 version 行）")
    parser.add_argument("--transmission-version", "-t", default="", help="指定 transmission-daemon 版本")
    parser.add_argument("--arch", "-a", default="arm64", choices=["arm64", "amd64"], help="目标架构")
    parser.add_argument("--seedark-src", default="", help="从本地 SeedArk 源码目录构建 WebUI（需 Go + pnpm 11+），优先级高于 --webui-binary 与 release 下载")
    parser.add_argument("--skip-frontend", action="store_true", help="配合本地源码构建：跳过前端 pnpm 构建，复用已有 frontend/dist 或 backend/web/dist")
    parser.add_argument("--pnpm", default="", help="指定 pnpm（可执行文件，或 pnpm.mjs/pnpm.cjs 路径；等价于环境变量 SEEDARK_PNPM）。不指定则先在 PATH 找，再找 node + 常见位置的 pnpm CLI")
    parser.add_argument("--webui-binary", default="", help="直接使用指定路径的 linux seedark 二进制，跳过 SeedArk 下载")
    parser.add_argument("--seedark-release", action="store_true", help="跳过本地源码检测，强制从 SeedArk 最新 release 下载 WebUI")
    parser.add_argument("--list-versions", action="store_true", help="列出可用的 transmission 版本")
    parser.add_argument("--verify", nargs="+", metavar="FPK", help="自检已生成的 fpk（结构 / checksum / 签名），不打包")
    args = parser.parse_args()

    arch = args.arch
    manifest_version = read_manifest_version()
    if not manifest_version:
        log("ERROR: 无法读取 manifest 版本号", "red")
        sys.exit(1)

    app_version = args.app_version.strip() or manifest_version
    parsed = split_app_version(app_version)
    if not parsed:
        log(f"ERROR: 应用版本号 {app_version!r} 不合法", "red")
        log("       支持 x.y.z（fnpack 1.3.x，可签名）、x.y.z.w[...]（多段，需 fnpack 1.2.x、不签名）、"
            "x.y.z-N（fnOS 不当作升级）", "red")
        sys.exit(1)
    upstream_in_app, legacy_suffix, app_revision = parsed
    log(f"App version: {app_version}", "cyan")

    # 多段版本号：fnpack 1.3.x 只收三段，先按三段打包、打包后写回完整版本
    # fnpack 1.2.x accepts multi-segment versions natively (no post-pack rewrite);
    # fnpack 1.3.x only accepts x.y.z[-N], so pack as three segments and rewrite after.
    fnpack_version = get_fnpack_version()
    if fnpack_version.startswith("1.2."):
        packaged_fnpk_version, need_version_rewrite = app_version, False
    else:
        packaged_fnpk_version, need_version_rewrite = fnpack_manifest_version(app_version)
    if packaged_fnpk_version is None:
        # 例如 4.1.4.1.10-2：split_app_version 放过了，但 fnpack_manifest_version 两段正则
        # 之间掉空返回 None。不拦的话会写出 `version = None`，fnpack 报 Invalid version "None"，
        # 真实原因被掩盖。
        log(f"ERROR: 应用版本号 {app_version!r} 无法转换成 fnpack 可接受的形态", "red")
        log("       支持 x.y.z、x.y.z-N；多段版本（4.1.4.1.10）请用 x.y.z.w 形态且不带 -N", "red")
        sys.exit(1)
    if need_version_rewrite:
        log(f"  {app_version} 是多段版本：交给 fnpack 的 version 用 {packaged_fnpk_version}，"
            "打包成功后写回完整版本号", "yellow")
        log("  该模式下必须 --nosign：改写 manifest 会让签名/checksum 失效", "yellow")
    if app_revision:
        log(f"  版本按 x.y.z-{app_revision} 处理（fnOS 把 -N 当第 4 段修订号："
            "先比前三段，相同再比 N）", "gray")

    # transmission-daemon 版本：优先 manifest 的 upstream_version 字段（应用版本第三段是发布号，
    # 与上游 patch 已解耦，不能再生硬取前 3 段）
    default_tr_ver = read_manifest_key("upstream_version") or upstream_in_app

    if args.list_versions:
        log("Fetching available transmission versions...", "yellow")
        try:
            releases = fetch_json(TRANSMISSION_RELEASES_URL)
            log("", "cyan")
            log("Available transmission versions:", "cyan")
            for rel in releases[:10]:
                ver = rel.get("tag_name", "").lstrip("v")
                log(f"  - {ver}", "gray")
        except Exception as e:
            log(f"ERROR: {e}", "red")
        return

    log(f"Target architecture: {arch}", "cyan")
    log(f"Platform: {get_platform()}", "cyan")

    target_version = args.transmission_version.strip() or default_tr_ver
    log(f"Transmission version: {target_version}", "cyan")

    log("========================================", "cyan")
    log(f"  Transmission for fnOS - Local Build", "cyan")
    log(f"  Version: {app_version}  Arch: {arch}", "cyan")
    log("========================================", "cyan")
    log("", "cyan")

    # [1/5] 构建目录
    log("[1/5] Setting up build directory...", "yellow")
    # 清空旧 app/cmd/config/wizard 目录：copy_tree 是合并复制（dirs_exist_ok=True），
    # 只清 app 时，仓库里删掉的脚本/配置还会留在包里（例如正在退役的迁移脚本）。
    for sub in ["app", "cmd", "config", "wizard"]:
        shutil.rmtree(os.path.join(BUILD_DIR, sub), ignore_errors=True)
    for d in ["app/bin", "app/ui", "cmd", "config", "wizard"]:
        os.makedirs(os.path.join(BUILD_DIR, d), exist_ok=True)
    log("  Build directory ready", "green")

    # [2/5] 复制项目文件
    log("[2/5] Copying project files...", "yellow")
    for sub in ["cmd", "config", "wizard"]:
        src = os.path.join(PROJECT_DIR, sub)
        if os.path.isdir(src):
            copy_tree(src, os.path.join(BUILD_DIR, sub))
    shutil.copy2(MANIFEST_FILE, BUILD_DIR)
    # 打包用的 manifest 就地改写两项（仓库 manifest 不动）：
    #   version  —— fnpack 1.3.4 只接受 x.y.z[-r]，多段版本先用三段打包、成功后写回（见 rewrite_fpk_version）
    #   platform —— fnOS 按 fpk 声明的平台判断可安装性。一个 fpk 只含一个架构的 ELF 二进制，
    #               按官方文档 all 仅用于「不含特定架构二进制」的包；声明 all 会被审核判为
    #               「声明支持双架构但只含单架构二进制」，上架审核不通过。
    platform_tag = {"arm64": "arm", "amd64": "x86"}[arch]
    build_manifest = os.path.join(BUILD_DIR, "manifest")
    with open(build_manifest, "r", encoding="utf-8", newline="") as f:
        lines = f.readlines()
    wrote_version = wrote_platform = False
    for i, line in enumerate(lines):
        body = line.rstrip("\r\n")
        if body.lstrip().startswith("#"):
            continue
        key = body.split("=", 1)[0].strip()
        eol = line[len(body):]
        if key == "version" and packaged_fnpk_version != manifest_version:
            lines[i] = f"version = {packaged_fnpk_version}{eol}"
            wrote_version = True
        elif key == "platform":
            lines[i] = f"platform = {platform_tag}{eol}"
            wrote_platform = True
    if wrote_version or wrote_platform:
        with open(build_manifest, "w", encoding="utf-8", newline="") as f:
            f.writelines(lines)
    if wrote_version:
        if need_version_rewrite:
            log(f"  Packaged manifest version: {manifest_version} -> {packaged_fnpk_version}"
                f"（fnpack 只收三段，打包后写回 {app_version}）", "gray")
        else:
            log(f"  Packaged manifest version: {manifest_version} -> {packaged_fnpk_version}（仓库 manifest 未改动）", "gray")
    if wrote_platform:
        log(f"  Packaged manifest platform: {arch} -> {platform_tag}（单个 fpk 只含该架构二进制）", "gray")
    else:
        log("  WARN: manifest 中没有 platform 行，包将不带架构声明（审核可能不通过）", "yellow")
    for icon in ["ICON.PNG", "ICON_256.PNG"]:
        p = os.path.join(PROJECT_DIR, icon)
        if os.path.exists(p):
            shutil.copy2(p, BUILD_DIR)
    log("  Project files copied", "green")

    # [3/5] transmission-daemon
    log("[3/5] Preparing transmission-daemon...", "yellow")
    daemon_target = os.path.join(BUILD_DIR, "app", "bin", "transmission-daemon")
    daemon_done = False
    # 缓存文件名一律带目标版本号：早期用「无版本名」做候选时，取不到新资产会回退到
    # transmission-daemon-musl-<arch>，而上一版本留下的同名缓存会被 is_elf() 接受，
    # 于是「manifest 写 4.1.5、包内 daemon 是 4.1.4」这种错版本包能构建成功。
    cache = os.path.join(BUILD_DIR, f"transmission-daemon-musl-{target_version}-{arch}")
    assets = transmission_asset_meta(target_version)
    for name in get_daemon_candidates(target_version, arch):
        size, sha = assets.get(name, (0, ""))
        if (os.path.exists(cache) and os.path.getsize(cache) > 0 and is_elf(cache)
                and file_matches(cache, size, sha)):
            shutil.copy2(cache, daemon_target)
            # 只有真的拿到 release 摘要/大小时才这么写；API 失败时如实说明只做了魔数校验
            if sha:
                verified = "已按 release 摘要校验"
            elif size:
                verified = "已按 release 资产大小校验"
            else:
                verified = "未取得 release 摘要，仅按 ELF 魔数复用"
            log(f"  Using cached binary: {name}（{verified}）", "green")
            daemon_done = True
            break
        if os.path.exists(cache):
            os.remove(cache)
        url = f"{GITHUB_RELEASES_URL}/v{target_version}/{name}"
        log(f"  Trying {name}...", "gray")
        # kind="elf"：下载侧直接校验 ELF 魔数；有 release digest 时再比 SHA-256
        if download_proxy(url, cache, name, kind="elf", expected_sha256=sha, expected_size=size):
            shutil.copy2(cache, daemon_target)
            daemon_done = True
            break
        if os.path.exists(cache):
            os.remove(cache)
    if not daemon_done:
        log(f"  ERROR: Failed to download transmission-daemon for {arch} (release v{target_version})", "red")
        sys.exit(1)
    if os.name != "nt":
        os.chmod(daemon_target, 0o755)

    # [4/5] WebUI（SeedArk 单二进制，Go+React 内嵌前端；默认本地源码构建，回退 release 下载）
    log("[4/5] Preparing WebUI (seedark)...", "yellow")
    manager_target = os.path.join(BUILD_DIR, "app", "bin", "seedark")
    os.makedirs(os.path.dirname(manager_target), exist_ok=True)

    # WebUI 来源优先级：--seedark-src > --webui-binary > 本地 ../SeedArk 自动检测 > release 下载
    src_dir = args.seedark_src
    if not src_dir and not args.webui_binary and not args.seedark_release:
        for name in ("SeedArk", "seedark"):
            auto_src = os.path.join(os.path.dirname(PROJECT_DIR), name)
            if os.path.isfile(os.path.join(auto_src, "backend", "cmd", "server", "main.go")):
                src_dir = auto_src
                log(f"  Detected local SeedArk source: {auto_src}（--seedark-release 可改用 release 下载）", "gray")
                break

    if src_dir:
        # 从本地源码构建（Go 交叉编译 + 可选 pnpm 前端构建）
        ok, err = build_seedark_from_src(src_dir, arch, manager_target, args.skip_frontend,
                                        pnpm_cmd=find_pnpm(args.pnpm))
        if not ok:
            log(f"  ERROR: 从本地源码构建 SeedArk 失败: {err}", "red")
            sys.exit(1)
        log(f"  Built seedark from source: {src_dir}", "green")
    elif args.webui_binary:
        # 直接使用预编译二进制
        if not os.path.isfile(args.webui_binary) or os.path.getsize(args.webui_binary) == 0:
            log(f"  ERROR: 指定二进制不存在或为空: {args.webui_binary}", "red")
            sys.exit(1)
        shutil.copy2(args.webui_binary, manager_target)
        log(f"  Using provided binary: {args.webui_binary}", "green")
    else:
        # 从 SeedArk 最新 release 下载对应架构二进制，解压出的 seedark 直接以原名落入 app/bin/
        ok, err = download_seedark(arch, manager_target)
        if not ok:
            log(f"  ERROR: 获取 SeedArk 失败: {err}", "red")
            sys.exit(1)
    if os.name != "nt":
        os.chmod(manager_target, 0o755)


    # 复制附加 UI 文件（桌面图标与 config）
    ui_target = os.path.join(BUILD_DIR, "app", "ui")
    for sub in ["config", "images"]:
        p = os.path.join(PROJECT_DIR, "app", "ui", sub)
        if os.path.exists(p):
            copy_tree(p, os.path.join(ui_target, sub))
    # 桌面图标必须是真 PNG：曾经 app/ui/images/*.png 被当成文本读写过一次，文件里
    # 塞满了 U+FFFD（EF BF BD），魔数变成 `EF BF BD 50 4E 47`。build.py 原样复制、
    # 打包也不校验，于是坏图标一路进了 4.1.4-1 的正式包，装到设备上桌面图标是空白。
    # 这里在打包前硬校验，坏文件直接让构建失败，别再发出去。
    for icon in sorted(glob.glob(os.path.join(ui_target, "images", "*.png"))):
        with open(icon, "rb") as f:
            magic = f.read(8)
        if magic[:8] != b"\x89PNG\r\n\x1a\n":
            log(f"  ERROR: 图标不是合法 PNG: {icon}（魔数 {magic.hex(' ')}）", "red")
            log("         app/ui/images/ 下的 png 必须是原始二进制，不能用文本编辑器改；"
                "从 git 历史或旧包 appcenter 目录取回原文件。", "red")
            sys.exit(1)
    log("  WebUI ready", "green")

    # [5/5] 构建 fpk
    log("[5/5] Building package...", "yellow")
    fnpack_url = get_fnpack_url()
    fnpack_name = fnpack_url.rsplit("/", 1)[-1]
    log(f"  fnpack {fnpack_version} ({fnpack_name})", "gray")
    fnpack_path = os.path.join(BUILD_DIR, fnpack_name)
    if os.path.exists(fnpack_path) and os.path.getsize(fnpack_path) > 0:
        log("  Using cached fnpack", "green")
    else:
        log("  Downloading fnpack...", "yellow")
        if not download_proxy(fnpack_url, fnpack_path, "fnpack", proxy=False):
            sys.exit(1)
    if get_platform() != "windows":
        os.chmod(fnpack_path, 0o755)

    fnpack_flags = fnpack_build_flags(fnpack_path, force_nosign=need_version_rewrite)
    ok, err, fpk_out = run_fnpack(fnpack_path, BUILD_DIR, fnpack_flags)
    if not ok:
        log("  ERROR: Build failed", "red")
        if err:
            log("  " + err[:2000], "red")
        sys.exit(1)
    log(f"  fnpack 产出: {os.path.basename(fpk_out)}", "gray")

    # 多段版本号：把完整版本写回包内 manifest（fnpack 只接受三段）
    if need_version_rewrite:
        ok_rw, err_rw = rewrite_fpk_version(fpk_out, app_version)
        if not ok_rw:
            log(f"  ERROR: 写回完整版本号失败: {err_rw}", "red")
            sys.exit(1)
        log(f"  已把包内 manifest.version 写回 {app_version}", "green")

    pkg_stem = package_file_stem()
    final_name = f"{pkg_stem}-{app_version}-{arch}.fpk"
    shutil.move(fpk_out, os.path.join(PROJECT_DIR, final_name))
    log("  Build successful!", "green")

    log("", "cyan")
    log("========================================", "green")
    log("  Build Complete!", "green")
    log(f"  Output: {final_name}", "green")
    log("========================================", "green")


if __name__ == "__main__":
    main()
