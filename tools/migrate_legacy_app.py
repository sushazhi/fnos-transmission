#!/usr/bin/env python3
"""migrate_legacy_app.py - 把旧包名 transmission 的数据迁到当前包名（在 NAS 上以 root 运行）

包名（manifest 的 appname）改过两次：transmission → fnos-transmission → Transmission-SeedArk。
每次改包名 fnOS 都把它当成一个全新的应用，旧数据不会跟过去，应用中心里也没有「升级」这一步。

⚠️ 本脚本的 APP_NAME 必须与 manifest 的 appname 一致（当前 Transmission-SeedArk）。
   写错的话脚本会对着一个不存在的 @appdata 目录快照/恢复：既看不到真实新数据，恢复也不落到
   应用真正使用的目录，表现是「跑完却说找不到数据」。可用环境变量 APP_NAME=<包名> 覆盖，
   或先 `grep '^appname' manifest` 核对。

新包的 install_callback 会在新目录还没初始化时从旧目录合并一次并把属主交给新应用。
但 fnOS 会在应用装上 / 升级完成 / 卸载后删除 @appdata/<包名>，只有 @appshare/<包名> 会留下，
所以建议在卸载旧应用之前先跑一次本脚本的阶段一（把旧数据快照到旧共享目录）。

用法（在 NAS 上执行，sudo -i 之后）：
    python3 migrate_legacy_app.py 1        # 阶段一：快照旧数据到 @appshare/transmission/.migrate-previous
    # 应用中心卸载旧应用（保留数据）→ 安装当前新包
    python3 migrate_legacy_app.py 2        # 阶段二：万一新应用没自动拿到数据，从快照恢复

不传阶段参数时两个阶段都执行（阶段二先判断是否真的缺数据）。
"""
import os
import posixpath
import shutil
import sys

APP_NAME = os.environ.get("APP_NAME", "Transmission-SeedArk")
LEGACY_NAME = os.environ.get("LEGACY_NAME", "transmission")
SNAPSHOT = ".migrate-previous"
MARK = ".migrate-previous-info"


def log(msg):
    print(msg, flush=True)


def new_initialized(data_dir):
    return os.path.isfile(posixpath.join(data_dir, "settings.json")) or bool(
        list_dir(posixpath.join(data_dir, "torrents")))


def legacy_present(legacy_data):
    return os.path.isfile(posixpath.join(legacy_data, "settings.json")) or bool(
        list_dir(posixpath.join(legacy_data, "torrents")))


def list_dir(path):
    try:
        return os.listdir(path)
    except OSError:
        return []


def chown_tree(path, user):
    """把整棵树交给应用用户；非 root 或用户不存在时退化为 package，失败只告警。"""
    try:
        import pwd
        uid = pwd.getpwnam(user).pw_uid
        for root, dirs, files in os.walk(path):
            for name in [root] + [posixpath.join(root, n) for n in dirs + files]:
                try:
                    os.lchown(name, uid, -1)
                except OSError:
                    pass
        return True
    except Exception:
        return False


def phase1(data_dir, share_dir, legacy_data, legacy_share):
    log("========== 阶段一：快照旧数据 ==========")
    if new_initialized(data_dir):
        log("新应用 %s 已有数据，迁移已完成 —— 退出" % data_dir)
        return 0
    if not legacy_present(legacy_data):
        log("旧数据目录不存在或为空（%s），无需快照" % legacy_data)
        return 0

    snap = posixpath.join(legacy_share, SNAPSHOT)
    log("[1/2] 快照 %s → %s" % (legacy_data, snap))
    if os.path.exists(snap):
        shutil.rmtree(snap, ignore_errors=True)
    os.makedirs(snap, exist_ok=True)
    try:
        for name in os.listdir(legacy_data):
            src = posixpath.join(legacy_data, name)
            dst = posixpath.join(snap, name)
            if os.path.isdir(src) and not os.path.islink(src):
                shutil.copytree(src, dst, symlinks=True)
            else:
                shutil.copy2(src, dst, follow_symlinks=False)
    except OSError as exc:
        log("快照失败：%s" % exc)
        return 1
    chown_tree(snap, LEGACY_NAME)

    log("[2/2] 旧共享目录保留：%s" % legacy_share)
    for name in list_dir(legacy_share):
        log("    " + name)

    log("")
    log("快照完成。接下来在应用中心：")
    log("  1) 卸载旧的 Transmission（数据选择「保留」）")
    log("  2) 安装当前新包（%s）—— 安装回调会探测 %s 并自动合并配置与种子，" % (APP_NAME, legacy_data))
    log("     若旧目录已被删除，也会自动从 %s 恢复" % snap)
    log("  3) 文件（下载内容）不会被搬动，只会把设置里的下载路径改到 @appshare/%s/downloads" % APP_NAME)
    return 0


def phase2(data_dir, share_dir, legacy_share):
    log("========== 阶段二：按需恢复 ==========")
    if new_initialized(data_dir):
        log("新应用已有数据，无需恢复")
        return 0

    snap = ""
    mark_file = posixpath.join(data_dir, MARK)
    if os.path.isfile(mark_file):
        with open(mark_file, encoding="utf-8", errors="replace") as f:
            for line in f:
                if line.startswith("MIGRATE_PREVIOUS="):
                    snap = line.split("=", 1)[1].strip()
    for cand in (snap, posixpath.join(share_dir, SNAPSHOT), posixpath.join(legacy_share, SNAPSHOT)):
        if cand and os.path.isfile(posixpath.join(cand, "settings.json")):
            snap = cand
            break
    else:
        log("找不到可用快照，无法恢复")
        return 1

    log("使用快照：%s" % snap)
    os.makedirs(data_dir, exist_ok=True)
    try:
        for name in os.listdir(snap):
            src = posixpath.join(snap, name)
            dst = posixpath.join(data_dir, name)
            if os.path.isdir(src) and not os.path.islink(src) and not os.path.exists(dst):
                shutil.copytree(src, dst, symlinks=True)
            else:
                shutil.copy2(src, dst, follow_symlinks=False)
    except OSError as exc:
        log("恢复失败（快照未动）：%s" % exc)
        return 1
    if not chown_tree(data_dir, APP_NAME):
        log("警告：无法把数据所有者改为 %s，请检查是否以 root 运行" % APP_NAME)
    log("已恢复 → %s" % data_dir)
    log("请到应用中心把 Transmission 停止再启动一次，daemon 才会读新配置")
    return 0


def main(argv):
    if os.geteuid() != 0:
        log("请用 root 运行（sudo -i 或 sudo python3 %s）" % argv[0])
        return 1
    vol = "1"
    stage = "all"
    for arg in argv[1:]:
        if arg in ("1", "2", "all"):
            stage = arg
        elif arg.isdigit():
            vol = arg
        else:
            log("用法：%s [卷号] [1|2|all]" % argv[0])
            return 1

    base = "/vol%s" % vol
    data_dir = posixpath.join(base, "@appdata", APP_NAME)
    share_dir = posixpath.join(base, "@appshare", APP_NAME)
    legacy_data = posixpath.join(base, "@appdata", LEGACY_NAME)
    legacy_share = posixpath.join(base, "@appshare", LEGACY_NAME)

    if stage in ("1", "all"):
        rc = phase1(data_dir, share_dir, legacy_data, legacy_share)
        if rc:
            return rc
    if stage in ("2", "all"):
        return phase2(data_dir, share_dir, legacy_share)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
