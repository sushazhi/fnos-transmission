# Transmission for fnOS 🚀

[![Transmission Version](https://img.shields.io/badge/Transmission-4.0.5-blue?style=flat-square)](https://github.com/transmission/transmission/releases)
[![WebUI](https://img.shields.io/badge/WebUI-Go%2BReact-green?style=flat-square)](https://github.com/sushazhi/SeedArk)
[![Platform](https://img.shields.io/badge/Platform-fnOS-green?style=flat-square)](https://www.fnnas.com/)
[![License](https://img.shields.io/badge/License-MIT-blue?style=flat-square)](LICENSE)

> 📌 **注意**：本应用支持 **ARM64 (aarch64)** 和 **amd64 (x86_64)** 架构，系统要求 **fnOS v1.2.0401 及以上**。
>
> 🧲 **PT 专用版（`pt` 分支）**：Transmission 上游固定为 **4.0.5**，默认开启公网 IPv6 监听；与商店版共用 `appname`，二者不并存。发布方式见下方「PT 专用版构建」。

---

## ✨ 特色功能

- 🎯 **轻量级** - 资源占用低，运行高效
- 📡 **完整协议** - 支持磁力链接、种子文件、DHT/PEX/LSD
- ⚡ **速度控制** - 灵活的速度限制和队列管理
- 🌐 **WebUI** - 内置Web界面，随时随地管理
- 📁 **下载目录选择** - 应用页面内可直接选择/打开下载目录（fnOS 文件选择器）
- 🔐 **网关免密** - 接入 fnOS 统一网关，登录系统后即可直接打开，无需设置账号密码
- 🔒 **RPC 认证免密** - 即使开启 RPC 认证，经统一网关访问时由代理自动注入凭证，无需再次登录
- 💾 **数据持久化** - 配置和下载数据保存在独立存储空间
- 🔄 **平滑升级** - 升级时自动备份和恢复数据（含种子数据）

---

## 📦 安装与更新

### 手动安装/更新

1. 打开 **应用中心**
2. 点击左下角 **手动安装**
3. 选择安装包

---

### PT 专用版构建（`pt` 分支）

- 版本号前三段与 Transmission 上游一致，第四段为构建日期：`manifest` 的 `version = 4.0.5.<YYYYMMDD>`（当前 `4.0.5.20261222`）、`upstream_version = 4.0.5`；发布标签为 `v4.0.5.<YYYYMMDD>`（当前 `v4.0.5.20261222`）。
- PT 分支固定使用 **fnpack 1.2.3**（支持四段版本号；不签名，也不接受 `--nosign`）。主分支仍使用 fnpack 1.3.4 签名打包。
- 与商店版共用 `appname = Transmission-SeedArk`，**不并存**；安装 PT 版会替换商店版。`4.0.5.x` 低于商店版 `4.1.5-1`，fnOS 不会把 PT 版当作商店版的升级，需先卸载商店版再安装 PT 版；PT 版每次把日期段递增，可在 PT 版之间正常升级。
- PT 版默认开启公网 IPv6 监听（`bind-address-ipv6 = "::"`、`lpd-enabled = true`），安装向导与应用设置仍可关闭；已有用户的选择会被保留。
- 每次构建：在 `pt` 分支把 `manifest` 的日期段改为当天 `YYYYMMDD`（同一天多次构建则顺延日期或手工递增数字段）并提交，然后打不可变标签 `v4.0.5.<YYYYMMDD>` 并推送。`v4.0.5` 这种三段标签只表示上游版本，不用于 PT 产物。

  ```bash
  # 先把 manifest 的 version 改为 4.0.5.20261222 并提交到 pt 分支
  git push origin pt
  git tag v4.0.5.20261222
  git push origin v4.0.5.20261222
  ```

- **定期同步主分支源码（手动 rebase）**：`pt` 分支保持为「main 最新提交 + PT 专用改动」的线性历史。定期执行：

  ```bash
  git fetch origin
  git switch pt
  git rebase origin/main
  # 冲突时解决后 git add <文件> && git rebase --continue
  git push --force-with-lease origin pt
  ```

  不要用 `git merge main` 或直接覆盖 `pt` 分支；rebase 后确认 `manifest` 仍是 `4.0.5.<日期>`、`upstream_version = 4.0.5`，工作流仍是 fnpack 1.2.3。若主分支修改了同名的版本号、IPv6 默认值或 workflow，rebase 时需按 PT 规则保留 PT 侧设置。

---

## 🔨 本地构建

统一使用跨平台 Python 构建脚本 `build.py`，**在 Windows / Linux / macOS 上命令完全一致**，仅需安装 Python 3.8+（项目本身即依赖 Python，无额外负担）。

### 环境要求

| 组件 | 要求 |
|------|------|
| Python | 3.8+（Windows / Linux / macOS 通用） |
| transmission-daemon | musl 全静态编译产物（无需动态库），构建时自动从 [GitHub Releases](https://github.com/sushazhi/fnos-transmission/releases) 获取 `transmission-daemon-musl-<版本>-<架构>` |
| SeedArk | 默认从本地 `../SeedArk` 源码构建（需 Go + pnpm 11+）；源码不存在时回退为从 [SeedArk Releases](https://github.com/sushazhi/SeedArk/releases) 下载对应架构的 WebUI 管理面板（Go+React 单二进制，原名 trpanel） |

### 一键构建

```bash
# 进入项目目录
cd fnos-transmission

# 运行构建（默认版本，默认架构 arm64）
python build.py

# 指定应用版本（x.y.z-N：前三段是版本线，N 是修订号）
python build.py --app-version 4.1.4-2

# 指定架构构建（amd64）
python build.py --arch amd64

# 指定 transmission-daemon 版本
python build.py --transmission-version 4.1.3

# 默认从本地 ../SeedArk 源码构建 WebUI（检测到源码目录即生效，需 Go + pnpm 11+）
python build.py

# 指定其他 SeedArk 源码目录
python build.py --seedark-src ../SeedArk

# 本地源码构建，但跳过前端 pnpm 构建（复用 frontend/dist 已有产物）
python build.py --skip-frontend

# pnpm 不在 PATH 时显式指定（可执行文件，或 pnpm.mjs / pnpm.cjs 路径）
python build.py --pnpm /path/to/pnpm          # 等价于环境变量 SEEDARK_PNPM

# 强制从 SeedArk 最新 release 下载 WebUI（跳过本地源码）
python build.py --seedark-release

# 直接使用预编译的 seedark 二进制
python build.py --webui-binary ./seedark-linux-arm64

# 列出可用的 transmission 版本
python build.py --list-versions
```

**参数说明**：

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `--app-version, -v` | 应用版本号（覆盖 manifest） | 读取 manifest |
| `--transmission-version, -t` | 指定 transmission-daemon 版本 | 应用版本前 3 段 |
| `--arch, -a` | 目标架构 `arm64` / `amd64` | `arm64` |
| `--seedark-src` | 指定本地 SeedArk 源码目录构建 WebUI（需 Go + pnpm 11+），优先级最高 | 自动检测 `../SeedArk` |
| `--skip-frontend` | 配合本地源码构建：跳过前端 pnpm 构建，复用已有 `frontend/dist` 或 `backend/web/dist` | — |
| `--pnpm` | 指定 pnpm（可执行文件，或 `pnpm.mjs`/`pnpm.cjs` 路径）；等价于环境变量 `SEEDARK_PNPM` | 先找 PATH，再找 node + 常见位置的 pnpm CLI |
| `--webui-binary` | 直接使用指定路径的 linux `seedark` 二进制，跳过 SeedArk 下载 | — |
| `--seedark-release` | 强制从 SeedArk 最新 release 下载 WebUI，跳过本地源码检测 | — |
| `--list-versions` | 列出可用的 transmission 版本 | — |

**构建特性**：
- **跨平台**：一份脚本在 Windows / Linux / macOS 通用，自动检测平台并选择对应的官方 `fnpack` 构建工具
  - 版本：统一 **fnpack 1.3.4**（支持签名打包；1.3.3 的 Windows 版本打包收尾会 `sync` 只读句柄而必失败，1.3.4 已修复，Windows/Linux/macOS 均已实测可出包）
  - 版本号：`x.y.z-N`（前三段是发版号，通常比上游版本高一个小版本；N 是同一版本线下的修订号），上游 Transmission 版本记在 `manifest` 的 `upstream_version` 字段（`tools/check_upstream.py` 会自动写入；手动发版时要自己补，否则 `build.py` 会退回取应用版本前三段，去拉不存在的 daemon 版本）。`-N` 是 fnpack 1.3.x 原生接受的形态，**可以正常签名**；四段写法（`4.1.4.1`）会被 fnpack 拒绝，只能打包后改写（未签名）
  - 签名：1.3.x 起 `build` 默认用已导入的开发者证书签名；本机没导入证书时 `build.py` 自动退回 `--nosign` 产出**未签名包**（仅本地调试，上架应用中心必须签名）
  - 回退旧工具：`FNPACK_VERSION=1.2.3`（签名开关会自动适配：1.2.3 不认 `--nosign`）
- **WebUI 内嵌**：多种来源，按优先级 `--seedark-src` > `--webui-binary` > 本地 `../SeedArk` 自动检测 > release 下载
  - **本地源码构建**（默认，检测到 `../SeedArk`）：在源码目录内执行 `pnpm install --frozen-lockfile` → `pnpm build` → 产物复制到 `backend/web/dist`，再 `CGO_ENABLED=0 GOOS=linux GOARCH=<arch> go build -trimpath ./cmd/server` 交叉编译，与 SeedArk 官方 Dockerfile 流程一致；需 Go 与 pnpm 11+
  - **release 下载**（无本地源码时回退，或 `--seedark-release` 强制）：从 [SeedArk](https://github.com/sushazhi/SeedArk) 最新 release 下载对应架构的 `seedark` 单二进制（Go + React 内嵌前端），以原名放入 `app/bin/`，无需本地 Go/Node 工具链
  - **预编译二进制**（`--webui-binary <file>`）：直接指定已编译好的 linux `seedark`
- **daemon 下载**：自动从 GitHub Releases 获取 musl 静态 `transmission-daemon`（候选资产 `transmission-daemon-musl-<版本>-<架构>` → `transmission-daemon-musl-<架构>` 多级回退），产物缓存在 `.local-build/` 供重复构建复用
- **GitHub 下载：先直连，超时才加速**：所有 GitHub 资产走 [`tools/gh_mirror.py`](tools/gh_mirror.py)，**优先直连**（不经第三方中转，境外/无墙链路通常最快）；直连 4s 内探测不通、返回错误页或明显龟速时，才按加速源顺序（`gh-proxy.com` → `v4.gh-proxy.org` → `ghfast.top` → `ghproxy.imciel.com`）接手；分片下载中直连卡住则那一片改派加速源并把直连整体降级。采用 **2MB 分片 + 8 路并发** 下载（单连接被节点限流在 0.3~0.5 MB/s，并发后才拿得到真实带宽）。下完统一校验大小 / 魔数 / SHA-256（GitHub 元数据里的 digest），错误页不会被当成成功
- **加速源地址表分两处、各管一段**：**构建期下载**（daemon / SeedArk / fpk 资产）用 [`tools/gh_mirror.py`](tools/gh_mirror.py) 的 `MIRRORS`；**应用内一键更新**由面板自己维护（SeedArk `update.go` 的 `UpdateMirrors` 内置常量，按运行时健康度动态排序）。因此本仓库不再往 fpk 里打包「加速源清单」文件；改地址时两处都要改
- 构建产物输出到项目根目录：`<appname>-<版本>-<架构>.fpk`（当前为 `Transmission-SeedArk-...`）

### 版本号规则（fnOS 比较行为实测）

应用中心判定「能否升级」的规则：**先按 `.` 比前三段数值，前三段相同再比 `-N`（N 默认 0）**。在真机上用 `fnos-cli app install-fpk --dry-run` 实测：

| 已安装 | 候选版本 | `canUpgrade` |
|---|---|---|
| `agent2api 3.6.1-1` | `3.6.1-2` | ✅ true（`-N` 之间按数值比较） |
| `agent2api 3.6.1-1` | `3.6.1-10` | ✅ true（不是字符串比较） |
| `agent2api 3.6.1-1` | `3.6.1-0` / `3.6.1` | ❌ false（无后缀 = 修订 0） |
| `transmission 4.1.4.1.9` | `4.1.4-2` / `4.1.4-9` | ❌ false（前三段 4.1.4 < 4.1.4.1.9） |
| `transmission 4.1.4.1.9` | `4.1.5` / `4.1.5-1` | ✅ true |
| `transmission 4.1.4.1.9` | `4.1.4.1.10` | ✅ true（五段按数值比较） |

发版策略（`tools/check_upstream.py` 自动执行）：**应用版本必须严格大于已发布版本**（fnOS 先比前三段，相同再比 `-N`），规则就两条：

- 上游版本线高于当前前三段 → 用上游版本 + `-1`（上游 `4.1.5` → `4.1.5-1`，上游 `4.2.0` → `4.2.0-1`）
- 其余情况（上游没变，或这条线已经发过）→ 前三段不动，修订号 +1（`4.1.4-1` → `4.1.4-2`）
- **SeedArk 上游有新版本**（Transmission 没变）→ 版本号最后一位 +1（修订号 +1，如 `4.1.5-0` → `4.1.5-1`），从 SeedArk 新版本的 `CHANGELOG.md` 挑主要条目（新增 / 修复，过滤 qBittorrent 专属与「优化」细节）写入 `changelog`，并把 `seedark_version` 更新为新版本；抓取失败时退回「同步上游 SeedArk &lt;版本&gt; 更新」

历史五段版本 `4.1.4.1.9` 只有前三段更高的号才越得过去，所以 `4.1.4-x` 更新不到它——这批设备要等上游出新版本后走 `4.1.5-1`（见上一节末尾）。

**应用版本 ≠ 上游版本**：上游 Transmission 版本由脚本写进 `manifest` 的 `upstream_version`，`build.py` 和 CI 靠它拉对应版本的 daemon；SeedArk 上游版本记在 `manifest` 的 `seedark_version`，月末检查据此判断 SeedArk 是否有更新。手动发版时这两个字段要自己补，否则 `build.py` 会退回取应用版本前三段，去拉不存在的 daemon 版本。

历史四/五段版本（`4.1.4.1`、`4.1.4.1.9`）只存在于旧包；四段写法 fnpack 1.3.x 不再接受，需要时只能「三段打包 + 打包后回写」（`build.py` 支持，但产物必须 `--nosign`）。

**同线混比判为「同版本」，不做归一**：已装 `4.1.4.0`、候选 `4.1.4-1` 时，四段写法的第 4 段是 `0`，与三段写法缺省的第 4 段相等，结论就是「无更新」——fnOS 这么判，SeedArk 的应用内更新检测也这么判。

曾经有一段兼容代码把四段 `4.1.4.0` 视作 `4.1.4-0`，让 `4.1.4-1` 被判为可更新。这段代码**已删除**，因为它的目的达不到：

- 它跑在设备自己的二进制里。停在 `4.1.4.0` 的设备用的是旧构建，里面没有这段逻辑，也就永远收不到「可更新」的提示——要装上它必须先更新，而要更新又得先装上它。
- 应用中心侧的升级判定完全在 fnOS 侧，不由本仓库控制。

存量设备真正能检测到、也确实升得上去的只有**前三段更高的版本线**：上游一发新版本（例如 `4.1.5`），发版号就跳到 `4.1.5-x`，`4.1.5 > 4.1.4.1.9 > 4.1.4.0`，纯点分比较就成立，任何解析器都不会判错。所以「上游出新版本就发下一条版本线」本身就是这条问题的答案，不需要额外的归一化。

### 历史兼容代码（`appname` 拆分遗留）

`appname` 从 `transmission` 改为 `Transmission-SeedArk` 时，fnOS 视为**两个独立应用**：新包拿到全新目录、新网关 socket。为了不让存量用户丢数据、丢配置、起不来，代码里保留了两处**临时兼容逻辑**（需按期退役），另有一处**永久性端口隔离**。

| # | 项 | 解决的问题 | 位置 | 性质 |
|---|---|---|---|---|
| 1 | 旧数据迁移 | 种子/任务在新目录里看不到 | [`cmd/migrate_from_transmission`](cmd/migrate_from_transmission) | 临时，`MIGRATE_UNTIL_UPSTREAM` |
| 2 | 旧配置沿用 | 安装生成的默认配置覆盖了用户真实配置，面板连不上 | [`cmd/install_callback`](cmd/install_callback) `find_old_settings()` | 临时，`LEGACY_CONFIG_UNTIL_UPSTREAM` |
| 3 | 独立端口 | 两个包抢 `9090`/`51413`，新包起不来（Bad Gateway） | [`cmd/main`](cmd/main) 端口常量 + `check_port_available()` | **永久**，无需退役 |

**第 1、2 项是同一批存量设备的两个配套动作，共用同一个截止版本 `4.1.5`，必须同步退役**（详见「[退役条件](#退役条件两处同步)」）。第 3 项是端口设计，属于永久方案，不参与退役。

> 这里曾经还有第 4 项「版本归一化」（把 `4.1.4.0` 视作 `4.1.4-0`，让 `4.1.4-1` 被判为可更新）。它已删除：这段代码只对携带它的新构建生效，停在 `4.1.4.0` 的存量设备跑的是旧二进制，拿不到它；存量设备实际能升级的是前三段更高的版本线（例如上游 `4.1.5` 对应的 `4.1.5-x`）。详见「[版本号规则](#版本号规则fnos-比较行为实测)」末尾。

#### 1. 旧数据迁移

旧应用的种子、任务状态、面板设置都在 `@appdata/transmission`，新应用读 `@appdata/Transmission-SeedArk`，装完会看到"任务全空"。迁移脚本把旧目录复制过来，由 [`cmd/install_init`](cmd/install_init) 在安装流程最早期调用。

- **只复制、不删除**：旧目录原样保留，可回退卸载。清理由用户自行决定
- **幂等**：新目录已有种子（`torrents`/`resume` 非空）就跳过，绝不覆盖
- **先写临时目录再落位**：中途失败不会留下半份数据被误判为"已迁移"
- **校验后再落位**：`settings.json` 必须复制成功，`torrents`/`resume` 条目数少于源就整体放弃
- **安装与升级都接入**：`install_init` 是主路径；`upgrade_init` 补一次

迁移后写 `.migrated_from_transmission` 标记。测试：`bash .local-build/test_migrate.sh`

> ⚠️ 空壳判定只看 `torrents`/`resume` 是否有文件，**不要**用 `settings.json` 大小或 `manager/` 是否为空——daemon 一启动就会写回 3000+ 字节的默认配置并生成 `manager/sa-state.json`、`stats.json`，按那些判断会把空壳误判成"已有用户数据"从而永久跳过迁移。

#### 2. 旧配置沿用

**真机故障**：新包装好后面板显示「已断开」，但种子文件都在、daemon 进程也正常。

**根因**：新目录的 `settings.json` 是安装模板（3038 字节），不是旧包用户真实配置（3013 字节）。字段差异导致 daemon 与 SeedArk 的连接参数对不上。

**修复**：`install_callback` 在生成默认配置**之前**先找旧包配置，找到就直接复制；沿用旧配置时 `download-dir` 保持旧值，不被向导默认路径覆盖。

测试：`bash .local-build/test_keep_old_settings.sh`

> 💡 排查提示：面板「已断开」时，**先对比新旧 `settings.json` 的字节数**，比查凭据快。这次就误判过凭据。

#### 3. 独立端口 + 占用自检

`appname` 拆分后 fnOS 视为两个独立应用，**允许同时运行**。早期两个包的默认端口相同（`rpc-port 9090` / `peer-port 51413`），旧包占住端口 → 新包 daemon 绑不上 → 静默退出 → 网关 **Bad Gateway**，而安装流程看起来一切正常，极难排查。

**曾尝试「新包启动时停掉旧包」，此路不通**：

> `config/privilege` 是 `run-as=package`，新包以自己的用户（如 uid 980）运行，旧包进程属于另一个用户（uid 990）。跨用户 `kill` 在系统层面被拒绝，`pkill` 静默失败——代码看起来执行了，实际什么都没做。官方文档明确 package 用户是隔离的；改 root 能解决但会放大安全风险，不可取。

**最终方案**：新包使用**独立端口**，从根上不冲突。

| 项 | 旧包 transmission | 新包 Transmission-SeedArk |
|---|---|---|
| `rpc-port` | 9090 | **9091** |
| `peer-port` | 51413 | **51414** |

同时 `start()` 开头加 `check_port_available()` 自检：端口被占时把明确原因写进 `TRIM_TEMP_LOGFILE` 并返回非 0，而不是让 daemon 静默失败。

测试：`bash .local-build/test_ports.sh`

> ⚠️ 换端口的影响：如果用户有外部工具（如 PT 客户端、qBittorrent 联动）连 `9090`，那连的仍是**旧包**。升级到新包后需要把这些工具的端口改成 `9091`。应用内面板不受影响（它读配置里的端口）。

#### 退役条件（两处同步）

以下两处代码**都只为服务「已发布过的 4.1.4.0 / 旧包名 transmission」这批存量设备而存在，共用同一个截止版本，必须同步下线**：

| 项 | 位置 | 常量 | 越线后行为 |
|---|---|---|---|
| 旧数据迁移 | `cmd/migrate_from_transmission` | `MIGRATE_UNTIL_UPSTREAM = "4.1.5"` | 拒绝执行并打印退役提示 |
| 旧配置沿用 | `cmd/install_callback` 的 `find_old_settings()` | `LEGACY_CONFIG_UNTIL_UPSTREAM = "4.1.5"` | 返回非 0，不再沿用旧配置 |

两处的判断依据一致：**应用版本前三段 > `4.1.5` 即视为越线**，也就是**上游进入 `4.1.4` 之后第 2 个小版本（`4.1.6`）或更高版本线（`4.2.0` 起）时，两处一起删除**。

**同一截止版本：`4.1.5`（`4.1.4` 之后的第一个小版本）。**

> 为什么不把截止值直接写成 `4.1.4`：上游发布 `4.1.5` 后我们发 `4.1.5-x`（该版本线的第一个号），存量 `4.1.4.0` 设备正是靠这次升级才第一次收到提示，而它的 `TRIM_APPVER` 前三段就是 `4.1.5`——截止值若取 `4.1.4`，这次升级自己就会触发退役，正好把这批设备应该拿到的数据迁移和旧配置关掉，重演「任务全空 + 面板已断开」。抬到 `4.1.5` 后，`4.1.5` 这一整条线都还在服务范围内，`4.1.6` 起才下线。

删除清单（本仓库）：

1. 删除 `cmd/migrate_from_transmission`，同时移除 `install_init` / `upgrade_init` 中的调用
2. 删除 `cmd/install_callback` 里的 `LEGACY_CONFIG_UNTIL_UPSTREAM` / `legacy_config_active` / `find_old_settings` 及调用段
3. 删除 `.local-build/test_migrate.sh`、`test_keep_old_settings.sh` 里的「退役守卫」场景
4. **整节删除「历史兼容代码」中第 1/2 项的说明与本节**（第 3 项「独立端口」是永久方案，保留）

> 为什么这两处要一起退役：它们都把旧包名 `transmission` 硬编码在里面，服务的是同一批存量设备。任何一个提前退役，存量用户就会踩坑（数据没迁过来 / 配置丢了）；任何一个延后退役，就会变成没人敢删的孤立逻辑——新装用户根本没有旧包，代码却仍在每次安装时执行一遍路径探测。
>
> **第 3 项「独立端口」不在退役清单里**：它不是兼容代码，而是 `appname` 拆分后的正式端口方案（新包 9091/51414，旧包 9090/51413），两个应用可以长期共存。
>
> 版本归一化原先是同一份清单里的第 4 项，已随兼容逻辑一起删除，见「[版本号规则](#版本号规则fnos-比较行为实测)」末尾。

### 签名打包（上架应用中心必须）

证书材料放在 `D:\fnos\signing`（**不在本仓库内**）：`developer.key`（私钥）+ `developer.crt`（开发者中心签发）+ `developer.csr`（申请时的请求文件，留着续签用）。签发规则见官方 [应用签名](https://developer.fnnas.com/docs/quick-started/app-signing/)。

```bash
# 0) 用仓库自带的 fnpack 1.3.4 导入证书（首次给 key+crt；同一私钥只换证书时只给 -crt）
FNPACK=.local-build/fnpack-1.3.4-windows-amd64
$FNPACK cert import -key ../signing/developer.key -crt ../signing/developer.crt
$FNPACK cert status            # 看 Subject / 有效期 / SHA256 指纹，确认是当前开发者账号的证书
```

- 导入后证书落在 `%APPDATA%\fnpack\certificates\`（Linux/macOS 在 `~/.config/fnpack/certificates/`），**之后 `build.py` 自动用它签名**，不需要每次再指定路径
- 也可以在打包时直接指路径（临时用别人的机器、不想导入本机时）：`fnpack build --key ../signing/developer.key --cert ../signing/developer.crt`
- 签名包里会多出 `META-INF/signature.json`、`META-INF/checksums.json`、`META-INF/developer.crt`（由 fnpack 生成，不要手工改包）
- CI 出签名包：仓库 Secrets 配 `FNPACK_KEY`（私钥 PEM）+ `FNPACK_CRT`（证书 PEM），workflow 会先 `fnpack cert import` 再打包；缺任一个会退回 `--nosign` 并输出 warning
- `--nosign` 的包只能本地调试验证，不能提交上架；私钥不要提交进仓库，也不要打进 fpk


**发版打包（一条命令出可审核的包）**：

```bash
python build.py --arch amd64 -v 4.1.4-2     # 已导入证书 → 自动签名
python build.py --arch arm64 -v 4.1.4-2
# 产物：Transmission-SeedArk-4.1.4-2-amd64.fpk / Transmission-SeedArk-4.1.4-2-arm64.fpk
#       文件名前缀取自 manifest 的 appname（= 应用唯一标识，必须与上传文件名一致）
```

> ⚠️ **`appname` 是包唯一标识，产物文件名必须与它一致**。应用中心上传时报「安装文件不属于当前应用，请上传包名一致的文件」，就是包内 `appname` 与文件名/应用中心登记的应用标识对不上。
>
> - 本仓库当前：`appname = Transmission-SeedArk`（包标识，决定产物文件名与安装目录），`display_name = Transmission`（应用中心/桌面显示的**名字**）。
> - `appname` 决定安装目录 `/var/apps/{appname}`、`etc`/`var`/`home` 数据目录和网关路径，**改它等于换一个应用**，应用中心不会把它当成旧应用的新版本，数据也不会自动继承（迁移方案见下一节）。
> - `display_name` 只影响显示名，可随时改，不影响包标识，也不需要改任何路径。
> - 改 `appname` 时连带项必须一起改：`desktop_applaunchname`（`{appname}.Application`）、`app/ui/config` 的入口 ID 与 `gatewaySocket`/`gatewayPrefix`、`cmd/main` 的 `GATEWAY_SOCK`/`GATEWAY_PREFIX`。
> - `config/resource` 里的共享目录名（`transmission`）是已有用户的下载目录，**不要跟着 `appname` 改**，否则老用户会丢失下载位置。
> - `appname` 拆分带来的历史兼容代码与端口方案（数据迁移、配置沿用、独立端口）见上文「[历史兼容代码](#历史兼容代码appname-拆分遗留)」。

构建会打印证书有效期（剩 30 天以内变黄提醒、已过期变红）：

```text
[5/5] Building package...
  检测到开发者证书（有效期至 2027-12-03，剩 361 天）→ 打包将签名
```

**上传前自检签名**（应用中心「包解析失败且原因指向签名」时先跑这个）：

```bash
python .local-build/verify_fpk_sig.py Transmission-SeedArk-4.1.4-2-amd64.fpk
# 应看到：checksum match: True，且 META-INF/ 下有 checksums.json / developer.crt / signature.json
# 再核对 signature.json 的 certificate_sha256 与 `fnpack cert status` 的 SHA256 指纹一致
```

- `fnpack` 拒绝签名（证书过期 / 已注销 / 与私钥不匹配 / 平台不符）时**不会**回退成未签名包，而是直接报错——这类包交上去必然解析失败，宁可构建失败
- 证书**过期前**就续签，别等过期再打包：过期期间出的任何包都无法上架，只能先在开发者中心拿到新证书

### 证书到期 / 续签（有效期 1 年，平台强制）

平台签发的证书带有明确有效期（当前这张：`Not Before 2026-12-03` → `Not After 2027-12-03`），**过了到期日，用旧证书签的包在解析阶段就会被拒**（缺少可信签名 / 证书无效），已上架的旧版本不受影响。

续签时**复用同一把私钥**最省事（证书里的开发者身份、指纹主体不变，CI 只需换 `FNPACK_CRT`）：

```bash
cd D:/fnos/signing
# 1) 用现有私钥重新生成 CSR（不要用 openssl req -new -newkey，那会新生成一把私钥，
#    之后必须同时换私钥+证书，否则报 "Certificate does not match the private key"）
openssl req -new -key developer.key -out developer-renew.csr \
  -subj "/CN=fnOS Development/O=fnOS/OU=P1"

# 2) 开发者中心 → 开发者证书管理 → 上传 developer-renew.csr → 下载新证书覆盖 developer.crt
#    （一个开发者同时只能有一张有效证书；新证书签发后旧证书即失效，别留着旧包再改）

# 3) 只更新本机证书，私钥不动
.local-build/fnpack-1.3.4-windows-amd64 cert import -crt ./developer.crt
.local-build/fnpack-1.3.4-windows-amd64 cert status      # 确认 Not After 已延后
```

- 私钥泄露或证书被注销时，必须**在新目录生成新私钥 + 新 CSR**，然后把新 key+crt 一起导入（`-key` 和 `-crt` 同时给）
- 换证书后**所有版本必须重新打包签名**，旧签名包不能再用

### 开发中重复测试（改包 → 装包 → 打开入口）

改完应用包后按这三步验证，别在没装过的包上反复改：

```bash
# 1) 生成本地调试包（本地导入证书后 build.py 默认签名；未导入时自动退回 --nosign）
python build.py --arch arm64

# 2) 安装到设备（应用中心 → 手动安装，或用 fnos-cli 预检后安装）
fnos-cli app install-fpk ./Transmission-SeedArk-4.1.4-2-arm64.fpk \
  --volume-id 1 --dry-run --yes \
  --custom-parameters '[{"key":"wizard_save_path","value":"/vol1/@appshare/transmission/downloads/"},{"key":"wizard_ipv6_public","value":"off"}]'

# 3) 打开桌面入口确认（网关路径 /app/Transmission-SeedArk；未登录时返回 invalid token 属正常）
curl -i http://<NAS_IP>:5666/app/Transmission-SeedArk/
```

- `--dry-run` 会真的把包上传并解析，输出里的 `packageVerification.status = verified` 才是签名/结构通过；`canUpgrade`、约束检查也一并在里面
- 安装向导有必填项，CLI 必须带 `--custom-parameters`（`wizard_save_path` 与 `wizard_ipv6_public`，后者 PT 版默认 `on`），否则会提示改用应用中心界面安装
- **同版本覆盖安装会被应用中心拒绝**（实测返回 `code 10236`）：重复测试要么先把版本号 +1（调试包），要么卸载旧版再装（注意 `@appdata/transmission` 会一起删）


### 本地构建常见坑（已内置自动处理）

| 现象 | 原因 | build.py 的处理 |
|------|------|----------------|
| `未找到 pnpm` | pnpm 不在 PATH（例如只有工具自带的 Node 运行时） | 自动探测 PATH → 全局 npm → corepack → `~/.dsh/dsh-runtimes/*/dependencies/{node,pnpm}`；也可 `--pnpm` / `SEEDARK_PNPM` 显式指定 |
| `'node' 不是内部或外部命令`（pnpm build 阶段失败） | 走「node + `pnpm.mjs`」方式时 node 不在 PATH，而 `pnpm build` 会再起一层 shell 执行 `vite build` | 自动把 node 所在目录补进子进程 PATH |
| fnpack 报 `Create tmp dir ...: Access is denied` / 打包中途 `open ...: Access is denied` | 进程默认临时目录受限，或缓存下来的 fnpack 二进制副本有问题 | 依次重试：默认临时目录 → 构建目录**之外**的独立临时目录（`.fnpack-scratch/`）→ fnpack 逐字节新副本；日志会打印第几次尝试成功 |
| fnpack 1.3.3 报 `Compress ...: sync ...: Access is denied` | 1.3.3 的 Windows 构建在打包收尾 `sync` 只读句柄，Windows 的 `FlushFileBuffers` 对只读句柄返回 `ERROR_ACCESS_DENIED`（上游 bug，与证书无关） | 升级到 fnpack 1.3.4（已修复） |
| fnpack 报 `Invalid version "4.1.4.1". Expected format: x.y.z[-r]` | 1.3.x 把 manifest 版本号收紧为 `x.y.z` / `x.y.z-<整数>` | 发版版本号已改为三段递增（`4.1.5`），`build.py` 会在打包前校验并给出提示 |
| 应用中心不把新包识别为新版本 | `x.y.z-N` 的 `-N` 在 fnOS 里按预发布处理，不会大于 `x.y.z.N`；四段版本又被 fnpack 拒绝 | 用三段 `x.y.z` 并把第三段 +1（实测结论见「版本号规则」） |
| fnpack 1.3.x 报 `Packing failed. Developer certificate is not configured.` | 1.3.x 起打包默认签名，本地没导入开发者证书 | 自动退回 `--nosign`；要正式签名先 `fnpack cert import -key developer.key -crt developer.crt` |
| 日志里出现乱码或 `UnicodeEncodeError` | Windows 控制台 GBK 编码 | stdout 以 `errors="replace"` 打开，不再因编码中断构建 |

> ⚠️ 手动调用 fnpack 时注意：fnpack 会把打包目录整体拷进临时目录，所以临时目录（`TEMP`/`TMP`）**绝不能落在打包目录 `.local-build/` 内**，否则会自我递归复制把磁盘塞满。

### CI 构建

GitHub Actions（`.github/workflows/build-and-release.yml`）自动为 **arm64** / **amd64** 双架构构建并发布：

- **musl 静态编译** transmission-daemon（Alpine 容器内全静态编译），产物上传至 `v<版本>` release；同名资产已存在时直接复用，手动触发时可勾选 `force_rebuild` 强制重编
- **fpk 打包**：下载 SeedArk 最新 release → 组装应用结构 → `fnpack`（1.3.4）打包 → 上传 artifacts；打 `v*` tag 时自动发布 release（含 fpk）。仓库 secrets 里同时配置 `FNPACK_KEY` / `FNPACK_CRT`（开发者私钥与证书 PEM）就签名打包，否则 `--nosign` 出未签名包并打 warning（上架应用中心必须签名）
- **下载也走加速**：复用 daemon 资产与 SeedArk 产物同样按加速源轮转，并用 `file` 校验确认为 ELF/tar.gz 才接受
- 触发方式：推送 `v*` tag、手动触发（workflow_dispatch）
- 产物位置：[Releases](https://github.com/sushazhi/fnos-transmission/releases)、CI 运行页面 artifacts

### 月末自动跟进上游

`.github/workflows/check-upstream.yml` 每月**最后一天**（UTC 03:23 = 北京时间 11:23）检查
[transmission/transmission](https://github.com/transmission/transmission) 与
[sushazhi/SeedArk](https://github.com/sushazhi/SeedArk) 有没有新版本：

| 上游情况 | 动作 |
|----------|------|
| **Transmission 有新版本** | 改 `manifest`（`version` = `x.y.z-N`、`upstream_version` = 上游版本，`changelog` **只保留最新版本这一条**）与 README 版本标注 → 提交 `main` → 打 tag `v<版本>` → 派发 `build-and-release.yml` 构建并发布 |
| **仅 SeedArk 有新版本** | `manifest` 的 `version` 最后一位 +1（修订号 +1，如 `4.1.5-0` → `4.1.5-1`）、`seedark_version` = 新版本，从 SeedArk CHANGELOG 挑主要条目写入 `changelog`（失败时退回通用描述）→ 提交 `main` → 打 tag → 派发构建并发布 |
| **两个上游都有新版本** | 版本号按 Transmission 规则确定（上游版本线更高则用该线第一个号，否则修订号 +1），同时更新 `upstream_version`、`seedark_version`，`changelog` 写入两条更新说明 → 提交、打 tag、派发构建 |
| **无新版本** | 不改任何文件、不提交、不打 tag、不构建，直接跳过 |

版本号规则：`x.y.z-N`，前三段是版本线、N 是修订号（fnOS 先比前三段、相同再比 N）。上游版本线变高时用该线第一个号（上游 `4.1.5` → `4.1.5-1`）；上游没变、或这条线已经发过时修订号 +1（`4.1.4-2` → `4.1.4-3`，手动勾选 `force` 同理）。

- **为什么「月末」用 `28-31` + 运行时判定**：GitHub Actions 的 cron 来自 POSIX cron 实现，`L`（月末）这类扩展没有被官方文档列为受支持字段，最坏情况是静默不触发。因此用确定受支持的 `28-31` 窗口，再在 job 里判一次「明天是不是 1 号」——等价于「今天是本月最后一天」，28/29/30/31 四种月份长度全覆盖。
- **为什么是独立 workflow**：GitHub 规定「用内置 `GITHUB_TOKEN` 推送 tag 不会触发其它 workflow」（防递归）。所以「定时检查 → push tag → 由 tag 触发构建」走不通，必须显式 `gh workflow run` 派发；只有 `workflow_dispatch` / `repository_dispatch` 被排除在该规则之外。
- **幂等/自愈**：提交后 manifest 版本已等于目标值，下次检查判定「无更新」直接跳过，不会重复发版。「无更新」分支不是简单退出，而是按 `manifest` 当前版本核对 tag 与 Release，缺什么补什么：①提交成功但 **tag 推送失败** → 下次补 tag；②「提交成功但派发失败」，或「Release 建了但 `.fpk` 上传失败」（`build-and-release.yml` 里上传失败不会让 job 变红）→ 下次核对 `v<版本>` 的 Release 是否**真的带齐 arm64/amd64 两个 `.fpk`**，缺则补一次派发。tag 推送与提交一样带 3 次重试。
- **`changelog` 只留最新一条**：`manifest` 的 `changelog` 同时是 Release notes 与「应用中心」的更新说明，累加历史条目只会让它随每次发版单调变长。所以每次写入都是「删掉全部旧版本条目 + 只放本次这一条」，不累加。条目识别形态为 `<br>v<数字>.<数字>.<数字>`；识别不出时（例如有人手写了一条不带 `v` 前缀的条目）只追加不裁剪，并打印警告而不是静默失效。
- **人工指定版本会被校验**：`--apply --upstream-version 4.1.4` 会先确认该版本确实存在于上游 tag，不存在则直接报错——避免把一个**永远构建不出来**的版本号提交进 `main`（那会让构建拉源码 404，而 `main` 上的版本号不会再被自动纠正）。
- 行尾：`.gitattributes` 对 `manifest`、`README.md`、`cmd/*` 强制 LF。CI 用 `grep`/`cut` 直接解析 `manifest` 取版本号，CRLF 会让 `\r` 混进版本号与包名。
- 检查逻辑在 [`tools/check_upstream.py`](tools/check_upstream.py)，可本地复现：`python3 tools/check_upstream.py --detect`（只检查不改动）、`--apply`、`--apply --force`、`--apply --upstream-version 4.1.4`。
- **注意**：GitHub 会在仓库连续 60 天无提交后自动停用定时 workflow（并给仓库所有者发邮件）。本 workflow 有更新时会提交，所以只要上游还在发版就不会被停；若上游长期无新版而收到停用通知，到 Actions 页面点一次 **Enable workflow** 即可。定时任务只在默认分支上生效，改动需先合入 `main`。

---

### 构建产物

| 文件 | 说明 |
|------|------|
| `Transmission-SeedArk-<版本>-<架构>.fpk` | fnOS 安装包（如 `Transmission-SeedArk-4.1.4-2-arm64.fpk`）；前缀取自 `manifest` 的 `appname` |
| `.local-build/` | 构建缓存目录（daemon / fnpack，可删除） |

---

## 💻 系统要求

| 项目 | 默认值 |
|------|--------|
| 访问地址 | fnOS 桌面图标（统一网关 `/app/Transmission-SeedArk`） |
| WebUI 服务 | SeedArk 直连 fnOS 统一网关（`Transmission-SeedArk.sock`） |
| RPC 端口 | 9091 (可在应用设置中修改) |
| 公网 IPv6 监听 | PT 版默认开启：IPv6 绑定 `::` 且开启 LPD；可在**安装向导或应用设置**中关闭 |
| 架构 | ARM64 (aarch64) / amd64 (x86_64) |

> 📌 **端口修改**：安装或应用设置中可自定义 RPC 端口

### 存储权限

- **读取/写入**：`transmission` 共享存储

---

## 🔧 端口配置

本应用采用 fnOS **统一网关**访问（桌面图标或固定网关地址 `/app/Transmission-SeedArk`），默认情况下无需修改端口。Web 界面由 `seedark`（SeedArk 管理面板）提供（直接监听 fnOS 统一网关 Unix socket，不对外暴露 TCP 端口），界面通过 RPC 连接本机 `transmission-daemon`。

| 服务 | 地址 | 说明 |
|------|------|------|
| Web 界面 | `/app/Transmission-SeedArk`（网关） | SeedArk（Go + React 单二进制，直连网关 socket） |
| Transmission RPC | 127.0.0.1:9091 | 可在**应用设置**中修改，管理界面自动跟随 |

> 📌 **说明**：通过统一网关访问始终使用固定地址；应用设置中的端口对应 Transmission RPC 服务端口。

### 公网 IPv6 监听（PT 版默认开启）

PT 专用版默认**开启公网 IPv6 监听**，便于 PT 站点获得 IPv6 入站 Peer 连接与做种连通性；如不需要，可在安装向导或应用设置中关闭：

| 状态 | `settings.json` 实际值 | 监听行为 |
|------|------------------------|----------|
| 关闭（可选） | `"bind-address-ipv6": "::1"`、`"lpd-enabled": false` | IPv6 对等连接 / uTP / DHT 仅绑定本机回环 `::1`，不开放公网 IPv6；LPD 关闭。IPv4 下载/做种、IPv4 DHT/PEX 不受影响 |
| 开启（PT 版默认） | `"bind-address-ipv6": "::"`、`"lpd-enabled": true` | 所有 IPv6 网卡监听 `51414/TCP`、`51414/UDP`（Peer/uTP/DHT）与 `6771/UDP`（LPD） |

- 开关在**安装向导**和**系统设置 - 应用 - Transmission - 设置**中均有提供，字段 `wizard_ipv6_public`：`on`（PT 版默认）/ `off`；设置页会回填当前实际状态，并明确提示开启后的安全风险；安装向导已精简为两步（公网 IPv6 监听 + 下载保存目录）
- PT 等依赖 IPv6 公网连接/做种的用户建议保持开启，以获得 IPv6 入站 Peer 连接
- 开启后公网 IPv6 可达的主机可以直接连接本服务，请仅在确有 IPv6 公网下载/做种需求时开启，并建议在路由器或防火墙中限制来源地址
- LPD 的 IPv6 组播套接字在 Transmission 4.x 中固定绑定 `::` 的 `6771/UDP`，不受 `bind-address-ipv6` 控制；因此关闭公网 IPv6 监听时会一并关闭 LPD（无法按协议族单独开关）
- 首次安装 PT 版或从没有该开关的旧版本升级时，会按 PT 版默认一次性迁移为开启；之后在设置页的选择会被保留（迁移标记文件 `${TRIM_PKGVAR}/.ipv6_listen_migrated`）
- `bind-address-ipv6` 缺失、为空或非法时会被上游回退为「启动时探测到的具体全局 IPv6 地址」（公网监听），因此 `cmd/main` 启动时按 PT 版默认修复为 `::` 并开启 LPD；用户显式关闭后则修复为 `::1` 并关闭 LPD。同时这也避免了 IPv6 前缀变化后 socket 仍绑旧地址、必须重启应用的问题（transmission#873）

---

### 应用设置字段：留空即不改

设置页（系统设置 - 应用 - Transmission - 设置）里的 WebUI 用户名、密码都是**可选**字段，留空表示保留现有值（与 qbittorrent 设置页一致）：

| 留空情况 | 结果 |
|----------|------|
| 用户名、密码都留空 | 两项都不改动，`settings.json` 里的 `rpc-username` / `rpc-password` 原样保留 |
| 只填密码 | 用户名不变，只更新密码 |
| 只填用户名 | 密码不变，只更新用户名 |

- [`cmd/config_init`](cmd/config_init) 不再回填用户名（当前账号只写进日志），避免把当前账号当成必填值原样写回；**端口会回填当前值**，防止「只改密码」这类操作顺手把自定义端口重置成向导默认值
- 非空值仍有约束：用户名 2-20 位、仅字母数字下划线；密码不少于 6 位。[`cmd/config_callback`](cmd/config_callback) 会在**停止服务之前**校验，不合法直接报错退出，不会留下一台被停掉却没人重新拉起的应用
- 密码改动后回调会调用 [`cmd/main`](cmd/main) 的 `write_secret` 刷新 `.rpc_secret`，网关免密注入不受影响


---

## 📁 项目结构

```
fnos-transmission/
├── app/                    # fnOS应用资源
│   ├── bin/                # 构建产生的可执行文件
│   │   ├── transmission-daemon  # Transmission守护进程（musl 全静态编译，无动态库依赖）
│   │   └── seedark # WebUI 后端（SeedArk，原名 trpanel；Go+React 单二进制，内嵌前端，直连 fnOS 统一网关）
│   └── ui/                  # 桌面图标与应用入口配置（前端已内嵌于 seedark）
│       ├── config          # 桌面应用配置
│       └── images/         # 应用图标
│           ├── icon_64.png # 64x64图标
│           └── icon_256.png # 256x256图标
├── cmd/                    # fnOS 生命周期脚本
│   ├── config_callback     # 配置后置
│   ├── config_init         # 配置初始化
│   ├── install_init        # 安装前初始化
│   ├── install_callback    # 安装后回调
│   ├── main               # 主服务控制脚本
│   ├── uninstall_init      # 卸载前清理
│   ├── uninstall_callback  # 卸载后清理
│   ├── upgrade_init        # 升级前备份
│   └── upgrade_callback    # 升级后恢复
├── config/                 # 配置文件
│   ├── privilege           # 权限配置（端口、挂载点）
│   └── resource            # 资源映射配置
├── wizard/                 # 向导UI定义
│   ├── config              # 配置向导
│   ├── install             # 安装向导
│   ├── upgrade             # 升级向导
│   └── uninstall           # 卸载向导
├── tools/
│   ├── check_upstream.py   # 月末检查 Transmission / SeedArk 上游版本并改写 manifest/README（供 CI 调用，可本地复现）
│   └── gh_mirror.py        # 构建期 GitHub 下载实现（加速源地址表、分片并发下载、完整性校验）
├── .github/workflows/
│   ├── build-and-release.yml  # 双架构构建 + 发布（tag / 手动触发）
│   └── check-upstream.yml     # 每月最后一天检查上游，有更新则改版本并派发构建
├── build.py                # 跨平台构建脚本（Windows/Linux/macOS）
├── LICENSE                 # 项目许可证
└── manifest                # 应用元数据
```

---

## ⚡ 应用内一键更新

WebUI 检测到新版本后可以直接在界面里下载 fpk 更新包，再按提示在「应用中心 → 手动安装」更新：

- **为什么先直连**：直连不经过第三方中转，既省一跳又免掉「代理节点限流」；代价是墙内直连要等一次超时，所以直连探测超时压到 4s、分片阶段直连无数据 8s 即改派，两次超时就整次降级到加速源，把代价限制在秒级。
- **为什么要分片并发**：GitHub release 资源在国内经常握手成功却拿不到数据；可用的第三方加速源单连接也被限流在 0.3~0.5 MB/s，**换源并不会更快**。真正的提速手段在于「多连接 + 多源分摊」——2MB 分片、最多 8 路并发，分片轮流分给清单里的加速源。
- **一致性怎么保证**：各加速源背后是同一个对象（ETag 一致），分片按 `Content-Range` 偏移写回、ETag 与探测基线不符即丢弃换源；拼接后再整文件比对 GitHub 的 SHA-256 摘要。上游只给 MD5 时按 MD5 校验并记日志；经代理下载却**没有任何摘要**时直接拒绝，不拿完整性换速度。
- **加速源地址表为什么要分两处**：构建期在 CI（GitHub 托管机房的网络）跑，应用内在用户 NAS 上跑，两者面对的网络完全不同——构建期实测出来的「哪个源快」推不到用户家里，所以应用内不读任何清单文件，只按运行时的分片健康度（连续失败降级 + EWMA 速度中位数 + 墙钟改派）动态排序。改地址时改两处：构建期 `tools/gh_mirror.py` 的 `MIRRORS`、应用内 SeedArk `update.go` 的 `UpdateMirrors`。

---

## 🔄 升级数据保护

升级时会自动备份和恢复数据到 `shares` 目录，确保配置和下载任务不丢失：

- **备份触发**：只要数据目录存在即备份（含空目录结构），备份前强制停止 daemon 确保 `torrents/resume` 完整落盘
- **单一备份**：备份目录固定为 `shares/.data_backup`，升级时仅保留最新一份（重建前清理旧备份），不按日期归档
- **恢复回退**：优先从备份信息文件定位备份目录；备份为空或缺失时不执行恢复，保留现有数据
- **失败容忍**：备份完整性校验失败时不终止升级（警告并保留备份），避免升级中断卡死

---

## 📚 开源项目

| 项目 | 版本 | 用途 | 许可证 |
|------|------|------|--------|
| [Transmission](https://github.com/transmission/transmission) | 4.0.5 | BitTorrent 客户端核心 | [GPL-2.0](https://www.gnu.org/licenses/gpl-2.0.html) |
| [SeedArk](https://github.com/sushazhi/SeedArk) | latest | WebUI 管理面板（Go + React 单二进制，内嵌前端，原名 trpanel） | MIT |

> 📌 **许可证说明**：本应用自身代码（生命周期脚本、构建工具、配置）以 [MIT](LICENSE) 许可证发布；包内聚合分发了 **Transmission（GPL-2.0）** 的 `transmission-daemon` 二进制与 **SeedArk（MIT，原名 trpanel）** 的 WebUI。Transmission 对应源代码与构建脚本的获取方式见 [LICENSE](LICENSE) 中的「Source code offer」。

---

## 🤝 支持与反馈

- [报告问题](https://github.com/sushazhi/fnos-transmission/issues) - GitHub Issues
- [飞牛论坛](https://club.fnnas.com/) - 社区讨论
- [fnOS 文档](https://docs.fnnas.com/) - 官方文档

---

## 🧭 开发者文档

- [应用错误异常展示处理](docs/ERROR_HANDLING.md) - fnOS 生命周期脚本的错误处理与日志约定

---

## 📝 更新日志

### v4.1.4-2
- 🔧 应用包名改为 `Transmission-SeedArk`（与商店登记包名一致），网关访问路径改为 `/app/Transmission-SeedArk`
- 🔧 安装包按目标架构分别声明 platform（amd64 包为 x86、arm64 包为 arm），修复声明为 `all` 导致上架审核不通过的问题
- ✨ 安装时自动继承旧版 transmission 的下载任务与设置（旧数据原样保留，不删除）
- 🔧 安装包使用 fnOS 开发者证书签名（fnpack 1.3.4），应用中心安装与上架审核会校验签名来源
- 🧹 移除「四段 `4.1.4.0` 视作 `4.1.4-0`」的版本归一化：它只在携带这行代码的新构建里生效，停在 `4.1.4.0` 的存量设备拿不到；这批设备会在上游出新版本、发 `4.1.5-1` 时收到更新提示
- 🧹 旧数据迁移 / 旧配置沿用的退役截止版本改为 `4.1.5`：`4.1.5` 一整条线仍在服务范围，`4.1.6` 起下线（详见「[退役条件](#退役条件两处同步)」）

### v4.1.3.3
- ✨ 新增 MCP 独立直连端口（默认 9094），AI 客户端可绕过统一网关直连 `/mcp`
- 🔧 transmission-daemon 改为 Alpine musl 全静态编译（static-pie，无 glibc 等动态库依赖），CI 自动双架构编译并复用已发布产物
- ✨ 管理面板升级为 [SeedArk](https://github.com/sushazhi/SeedArk)（Go+React 单二进制，原名 trpanel），构建脚本改为从 SeedArk 最新 release 自动下载打包
- ✨ 新增打开/选择下载目录（fnOS文件选择器）

### v4.1.1
- ✨ 升级至 Transmission 4.1.1

---

感谢 [Transmission](https://github.com/transmission/transmission) 和 [SeedArk](https://github.com/sushazhi/SeedArk)（原名 trpanel）开源项目的支持。
