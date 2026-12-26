# 一加 13（SM8750）Linux 6.18 内核 · GitHub 云端自动构建

基于 **[palazik/op13_kernel_6.18](https://github.com/palazik/op13_kernel_6.18)** 的一加 13 Linux 6.18 内核自动构建仓库。所有编译均在 **GitHub Actions 云端**完成，无需本地编译环境。

本仓库原为 6.6 OKI 通用构建脚本 fork，现已**全面切换至 6.18 并彻底摒弃 6.6 系列构建体系**：

- 已移除全部 8 个 `fastbuild_6.6.*.yml` 工作流、6.6 测试工作流、全部 `local/` 本地脚本、`zram_patch/`、`zram.zip`、ccache-ECS / faketime 时间劫持文件和 6.6 专用补丁。
- 旧版 6.6 代码完整保留在 [`legacy-6.6`](../../tree/legacy-6.6) 分支备查；此前发布的 6.6 Releases 保留不动。
- **本仓库不集成 SUSFS**（不提供 SUSFS 开关、不打 SUSFS 补丁、不编译 SUSFS 模块）。

---

## ⚠️ 适用机型与 ROM（刷前必读）

### 仅支持一加 13

| 项目 | 说明 |
| --- | --- |
| 支持机型 | **一加 13**（型号 `PJZ110` / `CPH2653` / `CPH2655` / `CPH2649`，SoC `SM8750`） |
| **不支持** | **一加 13T、Ace / Ace Pro / Ace V 系列、一加平板、真我（realme）其他机型，以及天玑 MT6991（天玑 9400+）机型** |
| 支持 Root | 官方原版 KernelSU（默认）/ BakaSU / KernelSU-Next（编译时可切换，也可选不内置） |
| 刷入包格式 | **AnyKernel3 zip**（基于手机当前 `boot` 重新打包内核，刷写前校验设备并备份） |

> **仅限一加 13。** 6.18 与原厂 6.6 的内核模块接口不同。构建时会把重新编译的厂商模块和内核自带模块打包进 `initramfs`，随内核一起交付。屏幕、触控、Wi-Fi 等驱动依赖一加 13 的硬件和 `vendor_boot` 中的原厂设备树。即使使用同款芯片，其他机型也可能无法启动。

### 已适配 / 验证的 ROM

- 上游实测通过：**ColorOS 16.0.10 CN**、**ColorOS 17.0.1**、**ColorOS 17.0.2.300**（test-96 起）。
- 本仓库已核对一加 13 最新全量包 **`PJZ110_17.0.2.300(CN01)`**（`ota_version=PJZ110_11.F.11_2110_202612081718`，2026-12-08 编译，Android 17 / ColorOS 17.0.2，安全补丁 `2026-12-01`，原厂内核 `6.6.118-android15-8-ge10635625ae9-abogki577807702-4k`）：
  - 其 `boot.img` 的 AVB `os_version=15`、`security_patch=2026-12-01`、`fingerprint=qti/sun/sun:15/AP3A.240617.008/1796703194534:user/release-keys` 与上游 `test-99` 内置值**完全一致**；
  - `test-96` 修复的 17.0.2.300 modem 保留内存（`dsm_partition_2_region`）与 Wi-Fi 热点信道切换崩溃问题均已包含。

---

## 内核特性（来自上游 6.18 移植 + 本仓库可选扩展）

### 上游原生内置（默认即有，无需额外开关）

- **内核底座**采用 Google ACK `android17-6.18-lts`（`test-99` 为 6.18.70）和 LLVM 22。SELinux 实际运行模式需在设备上确认。
- **上游驱动适配范围**包括显示与亮度、触控、Adreno 830、音视频、相机、指纹、Wi-Fi（`qcacld`）、基带和充电。具体组合仍需在目标 ROM 上验证。
- **Root 与环境隐藏基础**：内置 KernelSU（可选分支）、**NoMount**（VFS 层文件重定向，替代挂载，减少挂载痕迹）、**fgetpriority**（防止应用通过 `getpriority`/`ioprio_get` 探测其他应用/root 管理器）、tmpfs `XATTR`/`ACL`（支持 Mountify 等元模块）。
- **性能与网络（`perf=true` 默认开启）**：
  - Oryon 核心专属 `-mcpu=oryon-1` 调优、热路径 `-O3`、AutoFDO 和 SLUB sheaves。**安全取舍**也需要考虑。已审计的 `test-99` 默认配置关闭了 CFI、`HARDENED_USERCOPY`、`FORTIFY_SOURCE` 和 `SLAB_FREELIST_HARDENED` 等保护。关闭 `perf` 后也请核对实际构建的 `kernel.config`。
  - **ADIOS** 默认 IO 调度器、**BBRv3 + fq** 默认 TCP 拥塞控制（另含 CAKE/ETS）、**NEON 加速 LZ4**、f2fs ATGC 与 GC 调优。
  - **网络功能增强已默认内置**（`ipset`、`NETFILTER_XT_SET`、`addrtype`、IPv6 NAT/MASQUERADE、TTL/HL 修改等），本仓库额外将 `IP_SET_MAX` 提到 `65534`，并在 `/proc/config.gz` 中隐藏 `CONFIG_IP6_NF_NAT=y` 以避免部分 ROM 弹出「您的设备内部出现了问题」VINTF 提示。
  - 6.6 老脚本里的 Brutal 拥塞控制非主线算法，6.18 不再附带；`rekernel` 依赖一加 OKI 6.6 源码专有代码，ACK 6.18 中不存在，故一并去除。
  - **KPM（KPatch-Next）6.18 暂不支持，故不提供 `kpm_enable` 开关**：经实测，KPatch-Next 最新发布版 `0.13.5-2`（2026-01-20，内核适配止于 6.12）无法处理本 6.18.70 内核镜像（符号校验/重定位表查找失败）；根本原因是 Linux 6.18 把 `memblock_reserve` 改成了 `static __always_inline` 内联包装（真实实体符号改为 `__memblock_reserve`），而 KPatch-Next 的 `kptools` 和**设备端运行的 `kpimg` 本身**（`kernel/base/map.c`）都硬编码按 `"memblock_reserve"` 名字查找符号。因此即便绕过编译工具校验，开机时 `kpimg` 找不到符号也无法正常工作。需等待 KPatch-Next 上游完成 6.18 适配后再评估加入。

### 本仓库可选开关（云端 Run workflow 时可勾选）

- **防格基带保护 `baseband_guard`**（默认开启）：集成 `cctv18/Baseband-guard`（LSM 模块，已适配 6.18 的 `cred_security_struct` 等接口），阻止恶意脚本/程序对非白名单分区执行写入、`BLKDISCARD`/`BLKZEROOUT` 等破坏性 ioctl。默认放行 `boot`/`init_boot`（不影响 Kernel Flasher 刷内核），保护 `dtbo`、`vendor_boot`、`vbmeta`、`userdata`、`metadata`、`recovery` 等。
- **Droidspaces 容器 `droidspaces_enable`**（默认 `false`）：
  - `standard` 开启 `PID_NS`、`USER_NS`、`IPC_NS`、`SYSVIPC`、`POSIX_MQUEUE` 与 `NTSync`。Midas 在 RCU 保护下直接读取目标线程组的名称，避免跨 PID 命名空间按同号 PID 误查其他进程。通用 `kernel/pid.c` 保持上游行为。
  - `extend` 额外内置 **Lindroid EVDI** 虚拟显示驱动，将虚拟蓝牙 `hci_vhci.ko` 加入启动清单，校验依赖顺序。该组合仍属实验性，需在开机后确认 `/dev/vhci` 可用并实际创建虚拟显示。
- **启动诊断日志器 `logger`**（默认关闭）：开启后构建带 RAM 持久日志（固定 ramoops 地址跨重启保留）、60 秒未启动桌面自动转储阻塞任务、以及 panic/重启原地停住保留屏幕日志的救砖调试内核。

---

## 云端构建使用指南

1. 进入本仓库 **Actions** 页面。若为 fork 首次使用，点击 **“I understand my workflows, go ahead and enable them”** 启用工作流。
2. 左侧选择 **「一加13 6.18 内核云端构建」**（文件为 `.github/workflows/build.yml`）。
3. 点击右侧 **Run workflow**，按需选择参数后点击绿色 **Run workflow** 按钮。
4. 首次构建需要完整编译内核和驱动，任务超时上限为 340 分钟，后续耗时取决于 ccache 命中情况。
5. 构建会运行以下检查，任一关键步骤失败均会阻止发布。
   - 从打包后的 ZIP 测试机型、槽位、重复刷写、备份失败和写后读回。`test_ak3.sh` 在模拟原厂镜像和 `boot-full.img` 上核实安装退出码、实际写入、刷前备份、最终内核、头参数和 AVB 属性（含 SPL）。
   - 比对 ZIP 内核的内嵌配置与最终配置，确认内核包含压缩驱动层，检查模块名称冲突、加载清单、批量加载顺序和缺失依赖。两个 PM8008 驱动同名时，仅保留一加 13 原厂清单指定的 `qcom_pm8008-regulator.ko`。
   - 固定 BBG 和 HMBird II 的源码提交并核对 `pins.lock`。检查 HMBird 编译日志和最终模块内容，阻止占位模块混入。`check_op15_fallback.sh` 检查一加 15 替代驱动是否在允许列表内。
6. **发布范围**取决于分支与参数。`main` 默认配置通过后发布正式版。显式覆盖上游版本、修改后缀、选择其他内核组合或附带 `boot-full.img` 时发布预发布版，保留原来的 Latest。其他分支仅保留 Actions 工件。发布标签指向本次运行的 `GITHUB_SHA`。
   - 下载 `AnyKernel3_...zip` 和 `SHA256SUMS` 到同一目录，用 `sha256sum --ignore-missing -c SHA256SUMS` 核对已下载文件，确认刷机包本身显示 `OK`。
   - `kernel.config` 记录链接完整驱动层时的配置，包含最终启动参数。为兼容部分 ROM，`/proc/config.gz` 中 `CONFIG_IP6_NF_NAT` 显示为 `n`，其实际编译值以附件为准。`pins.lock` 和 `ksu-info.txt` 提供源码与 KSU 版本信息。
   - `module-report.txt` 按实际打包文件分别统计厂商模块、内核自带模块，并列出来自一加 15 的回退项。每次构建的数量可能不同。
   - Actions 工件保留 14 天。`release-files` 包含发布前的原始文件，`op13-618-debug-...` 包含日志、模块清单、基础配置 `gki/base.config` 与最终配置 `gki/kernel.config`。

**如何判断驱动是否可用**

上游的 `op13_modload_tolerate=1` 允许系统在部分模块加载失败后继续启动，调用方可能收到成功返回。清单和版本检查只能确认打包情况。真机启动后应查看 `dmesg` 中的 `did not load` 和 `answered as loaded`，再检查 `/sys/module/` 中的 `msm_drm`、`msm_kgsl`、`qca_cld3_peach_v2`、`oplus_bsp_sched_ext` 等，实际测试亮屏、触控、Wi-Fi 和基带。CI 不验证真机启动、硬件功能或数据解密。

### 构建参数一览

| 参数 | 可选值 / 说明 | 默认值 |
| --- | --- | --- |
| `ksu_type` | `ksu`（官方原版 tiann/KernelSU，最稳）/ `bakasu`（BakaSU）/ `ksunext`（KernelSU-Next 官方 `dev`）/ `none`（不内置 KSU） | `ksu` |
| `baseband_guard` | 是否启用防格基带保护（BBG） | `true` |
| `droidspaces_enable` | `false` / `standard` / `extend` | `false` |
| `kernel_suffix` | 自定义内核版本后缀（作为 `LOCALVERSION` 替换默认的 `-palaziks.ShiftPorts`，仅限字母数字 `._-`） | 空（用上游默认） |
| `upstream_ref` | 临时指定上游 `palazik/op13_kernel_6.18` 的 tag（如 `test-100`）、分支（如 `main`）或 commit；留空则读取根目录 `UPSTREAM_REF` 文件 | 空（读文件，当前 `test-99`） |
| `perf` | 上游性能调优（Oryon/AutoFDO/ADIOS/BBRv3/NEON LZ4 等） | `true` |
| `logger` | 启动诊断日志器（卡死/不开机调试） | `false` |
| `memcomp` | 实验性 memcomp 原地内存压缩替代 zram（需 `perf=true`） | `false` |
| `release_boot_img` | 额外在 Release 中附带 `boot-full.img`（**默认不建议开启**，原因见下文 SPL 说明） | `false` |
| `clean_ccache` | 构建前先删除仓库内所有 `ccache-*` Actions 缓存 | `false` |

### 维护辅助工作流

- **「同步上游 6.18 新版本检测」**（`.github/workflows/sync-upstream.yml`）：
  - 每天北京时间凌晨自动运行一次，也可手动运行。手动取消勾选 `latest_tag_now` 时仅检查版本。
  - 分页查询 `palazik/op13_kernel_6.18` 的 `test-NN` 标签，按数字比较版本。发现更新时创建 `sync/upstream-test-NN` 分支并发起 PR。已有同名 PR 会直接复用。已有同名分支时保留其提交，若 `UPSTREAM_REF` 不符则停止并提示人工检查。
  - 创建 PR 失败时，尝试通过 Issue 提醒。两种方式都不可用时任务会失败，Actions 摘要提供手动创建 PR 的链接。
  - **合并该 PR 到 `main`** 后，因为变更了 `UPSTREAM_REF` 文件，会自动触发一次云端构建（若因 GITHUB_TOKEN 权限未自动触发，手动运行一次 `build.yml` 即可）。
- **「清理仓库工作流」**（`clean_workflow.yml`）只清理已结束的运行。按数量或天数保留，默认保留最近 10 条。输入 `DELETE` 才会执行。**保留数量为 0 会清空全部符合条件的记录。**
- **「清理编译缓存 (ccache)」**（`cleaner.yml`）：输入 `DELETE` 确认后清理 `ccache-*` 缓存（可选同时清理 `host-tools` 缓存），用于释放 GitHub 10 GB 缓存配额。

---

## 刷入与回退指南

### 安装 AnyKernel3 zip（推荐）

1. **刷前准备**。记录当前 ROM 版本、补丁级别和槽位。将重要数据、当前 `boot` 备份及与当前 ROM 匹配的原厂 `boot.img` 分别保存到手机以外，确认备份可读。确保 `Download` 目录可写且有足够空间存放完整的 `boot` 分区镜像。
2. **手机已有 Root**。安装 [Kernel Flasher](https://github.com/capntrips/KernelFlasher/releases) 或 [Horizon Kernel Flasher](https://github.com/libxzr/HorizonKernelFlasher/releases)，选择已核验的 `AnyKernel3_....zip` 刷入当前活动槽位。
3. **第三方 Recovery**。使用适配的 TWRP 时须能读取设备属性并解锁用户存储。检查失败时请停止，勿跳过校验。

**写入前的两项检查**

- 安装脚本要求 `ro.soc.model=SM8750` 和有效的 `_a` 或 `_b` 槽位。`ro.product.device`、`ro.product.vendor.device`、`ro.vendor.product.device` 中至少一项须有值，所有非空值都必须是 `OP5D0DL1` 或上表中的一加 13 型号。仅有 `sun` 或芯片型号无法确认机型。
- 每次安装都将**目标槽位的刷前镜像**另存到 `Download/op13-boot_a-时间-随机串/boot.img`（B 槽为 `op13-boot_b-…`）。安装脚本同步文件并逐字节比对，创建、写入、校验或重命名失败都会中止。请勿用 `.partial` 文件恢复。重刷会保留旧备份，刷前镜像可能已有第三方修改。

**写入后**，安装脚本会从目标分区读回新镜像长度的数据并逐字节比对。确认安装成功且读回校验通过后再重启。若写入或读回失败，分区可能只写入了一部分。**请勿重启**，保留刷前备份和日志，先确认当前槽位可恢复。

这些检查适用于包含本次修复的新构建。历史 Release 中的安装脚本不会随仓库更新。

### Root 相关注意事项

- **官方 `ksu`（默认）**：安装官方 [KernelSU releases](https://github.com/tiann/KernelSU/releases) 或最新 CI 构建的管理器 App。
- **`bakasu`**：安装 [BakaSU](https://github.com/Baka-SU/BakaSU/releases) 管理器。
- **`ksunext`**：安装 [KernelSU-Next](https://github.com/KernelSU-Next/KernelSU-Next/releases) 管理器（本仓库使用官方 `KernelSU-Next/KernelSU-Next` 的 `dev` 分支源码，管理器签名按官方 KSUNext 默认配置）。
- **切换内核前检查旧 Root 方式**：如果你之前刷的是通过**修补 `init_boot`** 加载的 KernelSU 模块（LKM）版本（例如上游 test-78~88，或自己用 boot 修补工具往 `init_boot` 注入过 `kernelsu.ko`），刷本内核前**必须先刷回官方原版 `init_boot.img`**（可从上方的全量包/OTA 包提取，或使用上游 `tools/remote_payload.py` 单独下载），否则 KernelSU 会被加载两次导致异常。本内核 Root 已内置在 kernel 中，不依赖也不修改 `init_boot`。
- **模块挂载与隐藏**：内核已内置 **NoMount**、**fgetpriority** 和 tmpfs `XATTR`/`ACL`。本仓库**不带 SUSFS**，环境隐藏建议组合：
  - NoMount 方案：在 KernelSU 管理器中安装 NoMount 的 meta module（[NoMount releases](https://github.com/maxsteeel/nomount/releases)）；
  - 或其他元模块方案：[mountify](https://github.com/backslashxx/mountify)、[meta-overlayfs](https://github.com/KernelSU-Modules-Repo/meta-overlayfs)、hybrid mount 等，配合你常用的隐藏/环境模块使用。

### 关于 `boot-full.img` 与补丁级别（SPL）降级风险

AK3 替换**当前** `boot` 中的内核。若之前刷过其他镜像或改过补丁级别，即使重打包前后的 AVB 属性一致，也无法据此确认它们与原厂 ROM 匹配。CI 没有运行真机 KeyMint，无法验证回退后能否解密 `/data`。

`release_boot_img` 默认关闭。上游 `test-99` 的 `boot-full.img` 自带固定的 `security_patch=2026-12-01`。根据 [Android 密钥版本绑定机制](https://source.android.com/docs/security/features/keystore/version-binding)，密钥可能与启动补丁级别绑定并在使用时升级。启动更高补丁级别的镜像后再回退，部分密钥可能无法使用。即使通过 `fastboot boot` 临时启动，也无法保证运行中的系统不会改变持久密钥状态。

**回退前**请再次核对目标槽位、ROM 构建版本、补丁级别和原厂镜像来源。恢复原厂 `boot.img` 或修改 SPL 都不能保证正常启动或解密数据。若出现解密失败或反复进入 Recovery，请停止刷写，保留备份和日志，避免清除数据。

---

## 上游已知问题（沿用 palazik 说明）

- **待机耗电高于 6.6**：目前测试息屏电流约 70–90 mA（官方 6.6 同 Wi-Fi 下约 47 mA）。上游 issue #5 分析 SoC 未进入 `aosd`/`cxsd`/`ddr` 最深睡眠；`test-98`/`test-99` 已把部分 6.18 电源默认值改回 6.6（`fw_devlink=on` 等），实际改善幅度待真机测量。
- **CoreSight 日志刷屏**：运行中 `funnel_runtime_suspend` 可能频繁打印 `qdss already disabled` / `qdss already unprepared` 到内核日志（上游 issue #5，正在跟进修复）。
- 可选扩展（BBG 防格基带、Droidspaces `standard`/`extend` 的 EVDI、memcomp、各非默认 KSU 分支）属于在 6.18 移植底座上的额外组合，虽然工作流会严格校验**编译与配置生效**并做 AK3 刷写自测，但**真机开机、稳定性、隐藏效果需刷入者自行实测**；默认配置（官方 `ksu` + 上游默认底座）是上游验证最充分的路径。

---

## 仓库结构与工作原理（轻壳模式）

```text
├── UPSTREAM_REF                  # 默认上游版本（纯文本一行，如 test-99），同步 PR 只需改这一行
├── LICENSE                       # GPL-2.0（内核及相关开源组件许可证）
├── custom/                       # 我们的全部定制逻辑（构建时复制到上游目录注入）
│   ├── customize.py              # 注入源码版本、内核配置、驱动清单、AK3 打包和自测钩子
│   ├── anykernel.sh              # 一加 13 安装模板，检查机型、槽位、刷前备份与写后读回
│   ├── setup_ksu.sh              # fetch.sh 后替换/选择内置 KernelSU 源码（ksu/bakasu/ksunext/none），更新 pins.lock
│   ├── extra_prep.sh             # 在 prep_common.sh 末尾调用 patch_kernel.py（避开上游 perf_tune.py 冲突）
│   ├── patch_kernel.py           # BBG 安装与 CONFIG_LSM 修改、Midas/EVDI 适配、config.gz 展示调整
│   ├── extra_config.sh           # 在 config_gki.sh 的 olddefconfig 前用 scripts/config 写入额外配置、headers_install
│   ├── verify_config.sh          # 在 olddefconfig 后校验所有额外配置确实生效（防 Kconfig 静默丢弃）
│   ├── verify_image.py           # 对照 ZIP 核对最终配置与驱动层，检查加载清单并生成模块报告
│   └── patches/evdi_drm.patch    # Lindroid EVDI 驱动源码（extend 模式只提取新增文件，Kconfig/Makefile 用锚点插入）
├── tests/
│   ├── test_installer.sh         # 用 zip 内的 BusyBox 和模拟分区操作测试安装脚本
│   ├── test_image.py             # 测试配置、模块名称冲突与加载顺序检查
│   ├── test_release.py           # 离线测试发布工件校验和正式版、预发布版的选择
│   └── test_workflows.py         # 模拟 GitHub 与 Git，测试清理和同步逻辑
└── .github/workflows/
    ├── build.yml                 # 云端 6.18 全量编译 + 驱动回退检查 + AK3 双镜像自测 + GitHub Release 发布
    ├── sync-upstream.yml         # 定时/手动检测 palazik 最新 test-NN tag 并发起同步 PR
    ├── clean_workflow.yml        # 清理历史 Actions 运行记录
    └── cleaner.yml               # 清理 ccache / host-tools 缓存
```

每次构建先拉取 `UPSTREAM_REF` 指定的上游版本，再套用 `custom/` 钩子。构建脚本中的关键锚点缺失或重复时，注入会报错。升级上游时仍需检查接口、依赖和新版本的实际行为。

在安装了 Python 3、PyYAML、Bash、jq 和 GNU coreutils 的 Linux 环境中，从仓库根目录执行 `python3 -B -m unittest discover -s tests -v` 即可离线运行发布、镜像和工作流测试。安装器测试另需构建出的 ZIP 和可执行 ARM64 BusyBox 的环境。

另一个工程细节：上游构建目录固定使用短路径 **`/tmp/op13`**（而非仓库默认的长工作目录嵌套路径）。因为 `qca_cld3_peach_v2` 等 qcacld Wi-Fi 驱动单个编译命令带有数百个 `-I` 路径，默认工作区路径过长会导致编译命令超过 Linux 单参数 128 KB 上限（`/bin/sh: Argument list too long`），短路径可彻底避免该问题。

---

## 鸣谢与许可证

- 核心 6.18 移植：[palazik/op13_kernel_6.18](https://github.com/palazik/op13_kernel_6.18)
- 移植基础与性能调优：[JiaqiLi404/android_kernel_618_for_sm8550](https://github.com/JiaqiLi404/android_kernel_618_for_sm8550)、[walunt236/op13_kernel_6.18](https://github.com/walunt236/op13_kernel_6.18)、[JlANBA/op13_kernel_6.18](https://github.com/JlANBA/op13_kernel_6.18) 与 Shaosu 的 [HMBird II 6.18](https://github.com/JlANBA/op13_hmbird_II_6.18)
- 内核与驱动源码：[Google ACK](https://android.googlesource.com/kernel/common)、[OnePlusOSS](https://github.com/OnePlusOSS)
- Root / 隐藏 / 扩展组件：[tiann/KernelSU](https://github.com/tiann/KernelSU)、[Baka-SU/BakaSU](https://github.com/Baka-SU/BakaSU)、[KernelSU-Next](https://github.com/KernelSU-Next/KernelSU-Next)、[maxsteeel/nomount](https://github.com/maxsteeel/nomount)、[aerath-stuff/fgetpriority](https://github.com/aerath-stuff/fgetpriority)、[cctv18/Baseband-guard](https://github.com/cctv18/Baseband-guard)、Lindroid EVDI、[osm0sis/AnyKernel3](https://github.com/osm0sis/AnyKernel3)
- 原 6.6 项目：[cctv18/oppo_oplus_realme_sm8750](https://github.com/cctv18/oppo_oplus_realme_sm8750)

本仓库脚本及上游 GPL-2.0 内核/驱动代码遵循 [GPL-2.0](LICENSE) 许可证发布。
