#!/bin/bash
# migrate_legacy_app.sh - 把旧包名 transmission 的数据迁到当前包名（必须在 NAS 上以 root 运行）
#
# 为什么需要它
#   包名（manifest 的 appname）改过两次：transmission → fnos-transmission → Transmission-SeedArk。
#   每次改包名 fnOS 都把它当成一个全新的应用，旧数据不会跟过去，应用中心里也没有「升级」这一步。
#   新包的 install_callback 会在新目录还没初始化时从旧目录合并一次。
#
#   ⚠️ 本脚本里的新应用名必须与 manifest 的 appname 一致（当前 Transmission-SeedArk）。
#      写错的话脚本会对着一个不存在的 @appdata 目录快照/恢复：既看不到真实新数据，
#      恢复也不落到应用真正使用的目录，表现是「跑完却说找不到数据」。
#      可用 APP_NAME=<包名> 覆盖，或先 `grep '^appname' manifest` 核对。
#
#   fnOS 会在应用装上 / 升级完成 / 卸载后删除 @appdata/<包名>，只有 @appshare/<包名> 会留下
#   —— 所以必须在旧应用还在的时候，先把快照放进它的共享目录。
#
# 用法（在 NAS 上执行，先开 SSH 并 sudo -i）
#   bash migrate_legacy_app.sh 1                 # 阶段一：快照旧数据 + 备份旧共享数据
#   （应用中心卸载 Transmission 的「旧应用」（数据保留）→ 安装当前新包）
#   bash migrate_legacy_app.sh 2                 # 阶段二（仅当新应用没自动拿到数据）：从快照恢复
#
#   不传参数时两个阶段都跑一遍（第二阶段会先判断是否真的有数据缺失）。
set -uo pipefail

VOL="${1:-1}"
APP_NAME="${APP_NAME:-Transmission-SeedArk}"
LEGACY_NAME="${LEGACY_NAME:-transmission}"

DATA_DIR="/vol${VOL}/@appdata/${APP_NAME}"
SHARE_DIR="/vol${VOL}/@appshare/${APP_NAME}"
LEGACY_DATA="/vol${VOL}/@appdata/${LEGACY_NAME}"
LEGACY_SHARE="/vol${VOL}/@appshare/${LEGACY_NAME}"

if [ "${EUID:-0}" -ne 0 ]; then
    echo "请用 root 运行（sudo -i 或 sudo bash $0）" >&2
    exit 1
fi

new_initialized() {
    [ -f "${DATA_DIR}/settings.json" ] || [ -n "$(ls -A "${DATA_DIR}/torrents" 2>/dev/null)" ]
}

legacy_present() {
    [ -f "${LEGACY_DATA}/settings.json" ] || [ -n "$(ls -A "${LEGACY_DATA}/torrents" 2>/dev/null)" ]
}

phase1() {
    echo "========== 阶段一：快照旧数据 =========="
    if new_initialized; then
        echo "新应用 ${DATA_DIR} 已有数据，说明迁移已完成/用户已在使用新应用 —— 退出"
        return 0
    fi
    if ! legacy_present; then
        echo "旧数据目录不存在或为空（${LEGACY_DATA}）";
        return 0
    fi

    # 1) 旧应用目录整份快照到它的共享目录（共享目录在应用卸载后仍保留）
    echo "[1/2] 快照 ${LEGACY_DATA} → ${LEGACY_SHARE}/.migrate-previous"
    mkdir -p "${LEGACY_SHARE}/.migrate-previous"
    # 同样的数据放两份（.migrate-previous 给脚本读；.data_backup 保持历史形态便于人看）
    cp -a "${LEGACY_DATA}"/. "${LEGACY_SHARE}/.migrate-previous"/ || { echo "快照失败"; exit 1; }
    chown -R "${LEGACY_NAME}:${LEGACY_NAME}" "${LEGACY_SHARE}/.migrate-previous" 2>/dev/null || true

    # 2) 旧共享目录里已有的东西（下载文件、升级备份）原样保留即可，这里只列出来
    echo "[2/2] 旧共享目录保留：${LEGACY_SHARE}"
    ls -A "${LEGACY_SHARE}" 2>/dev/null | sed 's/^/    /'

    echo ""
    echo "快照完成。接下来在应用中心："
    echo "  1) 卸载旧的 Transmission（数据选择「保留」）"
    echo "  2) 安装当前新包（${APP_NAME}）—— 安装回调会探测 ${LEGACY_DATA} 并自动合并配置与种子，"
    echo "     若旧目录已被删除，也会自动从 ${LEGACY_SHARE}/.migrate-previous 恢复"
    echo "  3) 文件（下载目录）不搬动，只把设置里的下载路径改到 /vol${VOL}/@appshare/${APP_NAME}/downloads"
    echo "     若要沿用旧目录，安装/启动后到面板「设置」里重新选一次即可"
}

phase2() {
    echo "========== 阶段二：按需恢复 =========="
    if new_initialized; then
        echo "新应用已有数据，无需恢复"
        return 0
    fi
    local snap=""
    if [ -f "${DATA_DIR}/.migrate-previous-info" ]; then
        snap=$(grep '^MIGRATE_PREVIOUS=' "${DATA_DIR}/.migrate-previous-info" 2>/dev/null | cut -d= -f2-)
    fi
    if [ -z "$snap" ] || [ ! -f "${snap}/settings.json" ]; then
        if [ -f "${SHARE_DIR}/.migrate-previous/settings.json" ]; then
            snap="${SHARE_DIR}/.migrate-previous"
        elif [ -f "${LEGACY_SHARE}/.migrate-previous/settings.json" ]; then
            snap="${LEGACY_SHARE}/.migrate-previous"
        fi
    fi
    if [ -z "$snap" ]; then
        echo "找不到可用快照，无法恢复" >&2
        return 1
    fi
    echo "使用快照：${snap}"
    mkdir -p "$DATA_DIR"
    cp -a "${snap}"/. "${DATA_DIR}"/ || { echo "恢复失败，快照未动"; return 1; }
    # 属主改成新应用用户，否则 daemon / 面板写不了配置
    chown -R "${APP_NAME}:${APP_NAME}" "$DATA_DIR" 2>/dev/null || chown -R package:package "$DATA_DIR" 2>/dev/null || true
    echo "已恢复 → ${DATA_DIR}"
    echo "请到应用中心把 Transmission 停止再启动一次，daemon 才会读新配置"
}

case "${2:-all}" in
    1) phase1 ;;
    2) phase2 ;;
    all) phase1; phase2 ;;
    *) echo "用法：$0 [卷号] [1|2|all]"; exit 1 ;;
esac
