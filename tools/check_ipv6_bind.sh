#!/bin/bash
# tools/check_ipv6_bind.sh —— 只读自检：transmission daemon 的 peer 端口 IPv6 绑定是否绑死在具体地址上
#
# 背景：Transmission 4.x 在 bind-address-ipv6 为空（上游默认）时，会把 peer TCP/UDP 端口绑到
# 「启动时探测到的全局单播 IPv6 具体地址」，而 socket 只在启动或 bind 设置变化时重建。IPv6 前缀
# 变更、或隐私扩展临时地址轮换后，旧地址从网卡上消失，socket 仍绑着它 → 入站收不到、出站 IPv6
# 直接失败，只能重启 daemon（上游 issue #873，2019 年至今未修）。
# 本脚本只读：不改配置、不重启服务，只判断当前实例属于哪种情况。
#
# 用法（NAS 上）：
#   sudo bash tools/check_ipv6_bind.sh
#   DATA_DIR=/var/lib/transmission bash tools/check_ipv6_bind.sh
#   PEER_PORT=51413 bash tools/check_ipv6_bind.sh
#
# 退出码：0 = 通配绑定（不受地址变更影响）
#         1 = 绑在具体 IPv6 地址上（地址一变就需要重启）
#         3 = 未运行 / 无法判断

DATA_DIR="${DATA_DIR:-${TRIM_PKGVAR:-/var/lib/transmission}}"
CONFIG="${DATA_DIR}/settings.json"
LOG_FILE="${DATA_DIR}/transmission-daemon.log"

echo "== transmission IPv6 绑定自检 =="
echo "数据目录: $DATA_DIR"

if [ ! -f "$CONFIG" ]; then
    echo "未找到 $CONFIG —— daemon 可能从未启动过，或无权限读取"
    exit 3
fi

# --- 1) 读配置 ---------------------------------------------------------------
CONFIG_VAL=""
PEER_PORT_CFG=""
# python 侧一律输出 ASCII 哨兵（MISSING/EMPTY/PARSE_FAIL），避免中文在非 UTF-8 语言环境下
# 跨 python→bash 传输时编码不一致导致比对失败（中文只在 bash 里拼装输出）
if command -v python3 >/dev/null 2>&1; then
    PARSED=$(PYTHONIOENCODING=utf-8 python3 - "$CONFIG" << 'PYEOF'
import json, sys
try:
    with open(sys.argv[1], encoding='utf-8') as f:
        cfg = json.load(f)
except Exception:
    print("PARSE_FAIL")
    print("")
    raise SystemExit(0)
v = cfg.get("bind-address-ipv6")
if v is None:
    print("MISSING")
elif not str(v).strip():
    print("EMPTY")
else:
    print(str(v).strip())
print(cfg.get("peer-port") or "")
print(cfg.get("rpc-port") or "")
PYEOF
)
    CONFIG_VAL=$(printf '%s\n' "$PARSED" | sed -n '1p')
    PEER_PORT_CFG=$(printf '%s\n' "$PARSED" | sed -n '2p')
    RPC_PORT_CFG=$(printf '%s\n' "$PARSED" | sed -n '3p')
    # 没有 python3 时（或解析失败）回退到纯文本匹配
fi
case "$CONFIG_VAL" in
    ""|PARSE_FAIL)
        CONFIG_VAL=$(grep -o '"bind-address-ipv6"[[:space:]]*:[[:space:]]*"[^"]*"' "$CONFIG" 2>/dev/null | sed 's/.*:[[:space:]]*"\(.*\)"$/\1/')
        if [ -z "$CONFIG_VAL" ]; then
            CONFIG_VAL="MISSING"
        elif [ -z "$(printf '%s' "$CONFIG_VAL" | tr -d '[:space:]')" ]; then
            CONFIG_VAL="EMPTY"
        fi
        [ -z "$PEER_PORT_CFG" ] && PEER_PORT_CFG=$(grep -o '"peer-port"[[:space:]]*:[[:space:]]*[0-9]*' "$CONFIG" 2>/dev/null | grep -o '[0-9]*$')
        [ -z "$RPC_PORT_CFG" ] && RPC_PORT_CFG=$(grep -o '"rpc-port"[[:space:]]*:[[:space:]]*[0-9]*' "$CONFIG" 2>/dev/null | grep -o '[0-9]*$')
        ;;
esac

PEER_PORT_ENV="${PEER_PORT:-}"                 # 调用方显式指定的端口（最优先）
PEER_PORT="${PEER_PORT:-$PEER_PORT_CFG}"
PEER_PORT="${PEER_PORT:-51413}"
# 按进程名匹配监听项时用的进程名（容器/改名场景可覆盖；多个用 | 分隔）
PROC_PAT="${APP_PROC_PATTERN:-transmission-daemon}"

case "$CONFIG_VAL" in
    MISSING) SHOW_VAL="（缺失）" ;;
    EMPTY)   SHOW_VAL='"（空串）"' ;;
    PARSE_FAIL) SHOW_VAL='（读取失败）' ;;
    *)       SHOW_VAL="$CONFIG_VAL" ;;
esac
echo "bind-address-ipv6 = ${SHOW_VAL}"
echo "peer-port(配置)   = ${PEER_PORT_CFG:-未知}"
case "$CONFIG_VAL" in
    MISSING|EMPTY)  echo "                    ↑ 空/缺失 = 上游默认：daemon 会绑「探测到的具体 IPv6 地址」" ;;
    "::")           echo "                    ↑ 通配：内核自动跟随地址变化，无需重启" ;;
    PARSE_FAIL)     echo "                    ↑ 配置解析失败，请检查 $CONFIG" ;;
    *)              echo "                    ↑ 固定地址" ;;
esac

# --- 2) 实际监听 -------------------------------------------------------------
# 端口来源：PEER_PORT 环境变量 > 按进程名匹配（模板默认 peer-port-random-on-start=true，真实端口随机）
# > 配置里的 peer-port。
SS_TOOL=""
if command -v ss >/dev/null 2>&1; then
    SS_TOOL="ss"
elif command -v netstat >/dev/null 2>&1; then
    SS_TOOL="netstat"
fi

PORT_SOURCE="配置 peer-port"
LISTENERS=""
if [ "$SS_TOOL" = "ss" ]; then
    ALL_TCP=$(ss -tlnp 2>/dev/null)
    ALL_UDP=$(ss -ulnp 2>/dev/null)
    if [ -n "$PEER_PORT_ENV" ]; then
        PORT_SOURCE="环境变量 PEER_PORT=$PEER_PORT"
        LISTENERS=$(printf '%s\n%s\n' "$ALL_TCP" "$ALL_UDP" | grep -E "[:.]${PEER_PORT}[[:space:]]")
    else
        LISTENERS=$(printf '%s\n%s\n' "$ALL_TCP" "$ALL_UDP" | grep -E "$PROC_PAT")
        # 同进程的 RPC 监听（rpc-port）不是 peer 端口，排除掉，避免误判
        if [ -n "$LISTENERS" ] && [ -n "$RPC_PORT_CFG" ]; then
            LISTENERS=$(printf '%s\n' "$LISTENERS" | grep -vE "[:.]${RPC_PORT_CFG}[[:space:]]")
        fi
        if [ -n "$LISTENERS" ]; then
            PORT_SOURCE="按进程名匹配 $PROC_PAT"
        else
            LISTENERS=$(printf '%s\n%s\n' "$ALL_TCP" "$ALL_UDP" | grep -E "[:.]${PEER_PORT}[[:space:]]")
        fi
    fi
elif [ "$SS_TOOL" = "netstat" ]; then
    ALL_TCP=$(netstat -tln 2>/dev/null)
    ALL_UDP=$(netstat -uln 2>/dev/null)
    if [ -n "$PEER_PORT_ENV" ]; then
        PORT_SOURCE="环境变量 PEER_PORT=$PEER_PORT"
    fi
    LISTENERS=$(printf '%s\n%s\n' "$ALL_TCP" "$ALL_UDP" | grep -E "[:.]${PEER_PORT}[[:space:]]")
fi

if [ -z "$LISTENERS" ]; then
    echo ""
    echo "未发现 peer 端口监听（按：$PORT_SOURCE）。可能原因："
    echo "  · daemon 未运行（应用中心里是停止状态）"
    echo "  · 模板默认 peer-port-random-on-start=true，真实端口随机，且当前身份看不到进程名"
    echo "    → 请用 sudo 重跑本脚本，或先查到真实端口再：PEER_PORT=<端口> bash $0"
    exit 3
fi

echo ""
echo "-- 监听项（端口来源：$PORT_SOURCE）--"
printf '%s\n' "$LISTENERS"

# 本地地址：ss 形如 [::]:51413 / [2408:...]:51413，netstat 形如 :::51413 / 2408:...:51413
# 逐行去掉结尾的 :端口，再只保留含冒号的（即 IPv6）条目
V6_BOUND=$(printf '%s\n' "$LISTENERS" | awk '{print $4}' \
    | sed 's/:[0-9]*$//' | sed 's/^\[//; s/\]$//' \
    | grep ':' | sort -u)

# --- 3) 网卡上当前的全局 IPv6 ------------------------------------------------
GLOBAL_V6=""
if command -v ip >/dev/null 2>&1; then
    GLOBAL_V6=$(ip -6 addr show scope global 2>/dev/null | awk '/inet6/ {print $2}' | cut -d/ -f1 | tr 'A-F' 'a-f')
fi
echo ""
echo "-- 网卡上当前全局 IPv6 --"
if [ -n "$GLOBAL_V6" ]; then printf '%s\n' "$GLOBAL_V6"; else echo "(读不到，需要 ip 命令/权限)"; fi

# --- 4) 判定 -----------------------------------------------------------------
ISSUES=0
WILDCARD=0
echo ""
for addr in $V6_BOUND; do
    laddr=$(printf '%s' "$addr" | tr 'A-F' 'a-f')
    if [ "$laddr" = "::" ] || [ "$laddr" = "0:0:0:0:0:0:0:0" ]; then
        WILDCARD=1
        echo "监听绑定: [::] 通配 —— 正常，IPv6 地址变更后内核自动跟随，不需要重启"
    else
        ISSUES=1
        if [ -n "$GLOBAL_V6" ] && printf '%s\n' "$GLOBAL_V6" | grep -qx "$laddr"; then
            echo "监听绑定: [$laddr] 具体地址（当前仍在网卡上）"
            echo "          → 现在能用，但地址一变（前缀变更 / 临时地址轮换）就失效，必须重启应用"
        else
            echo "监听绑定: [$laddr] 具体地址，且该地址已不在网卡上"
            echo "          → 已中招：入站 IPv6 收不到（端口看着在听、实际不可达），出站 IPv6 也会失败"
            echo "          → 眼下只能重启应用恢复；根治见下面的修复命令"
        fi
    fi
done

# --- 5) 日志线索 -------------------------------------------------------------
if [ -f "$LOG_FILE" ]; then
    LINES=$(grep -a "source address" "$LOG_FILE" 2>/dev/null | tail -3)
    if [ -n "$LINES" ]; then
        echo ""
        echo "-- 日志里 ip_cache 探测到的源地址（每 30 分钟刷新，但 socket 不会重绑）--"
        printf '%s\n' "$LINES"
    fi
fi

echo ""
if [ "$ISSUES" = 1 ]; then
    echo "结论：受影响 —— peer 端口绑在具体 IPv6 地址上。"
    case "$CONFIG_VAL" in
        MISSING|EMPTY)
            echo "      配置里 bind-address-ipv6 为空/缺失，正是上游默认行为；修复："
            echo "      /var/apps/${TRIM_APPNAME:-Transmission-SeedArk}/cmd/main fix_ipv6_bind && /var/apps/${TRIM_APPNAME:-Transmission-SeedArk}/cmd/main restart"
            ;;
    esac
    exit 1
fi

if [ "$WILDCARD" = 1 ]; then
    echo "结论：正常（通配绑定），IPv6 地址变更后无需重启应用。"
    exit 0
fi

echo "结论：只看到非 IPv6 监听，无法判断（该实例可能未启用 IPv6）"
exit 3
