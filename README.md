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
| 支持机型 | **一加 13**（型号代码：`PJZ110` / `CPH2653` / `CPH2655` / `CPH2649`，SoC：`SM8750`，设备代号 `sun`） |
| **不支持** | **一加 13T、Ace / Ace Pro / Ace V 系列、一加平板、真我（realme）其他机型，以及天玑 MT6991（天玑 9400+）机型** |
| 支持 Root | 官方原版 KernelSU（默认）/ BakaSU / KernelSU-Next（编译时可切换，也可选不内置） |
| 刷入包格式 | **AnyKernel3 zip**（只替换手机当前 `boot` 里的内核，保留原 boot 头、AVB footer 与安全补丁级别） |

> 6.6 时代 GKI 只换 `Image` 即可跨小版本/跨机型兼容，而 **6.18 与原厂 6.6 的 KMI 完全不同**：本内核将 700+ 个厂商驱动模块针对 6.18 全部重新编译，作为「驱动层 initramfs」直接链接进内核镜像，并使用一加 13 自己的屏幕驱动、Wi-Fi 驱动与手机原厂设备树（`vendor_boot` 里的 DT）。因此**切勿刷到非一加 13 机型上**，否则可能不开机、无显示、无触控或基带异常。

### 已适配 / 验证的 ROM

- 上游实测通过：**ColorOS 16.0.10 CN**、**ColorOS 17.0.1**、**ColorOS 17.0.2.300**（test-96 起）。
- 本仓库已核对一加 13 最新全量包 **`PJZ110_17.0.2.300(CN01)`**（`ota_version=PJZ110_11.F.11_2110_202612081718`，2026-12-08 编译，Android 17 / ColorOS 17.0.2，安全补丁 `2026-12-01`，原厂内核 `6.6.118-android15-8-ge10635625ae9-abogki577807702-4k`）：
  - 其 `boot.img` 的 AVB `os_version=15`、`security_patch=2026-12-01`、`fingerprint=qti/sun/sun:15/AP3A.240617.008/1796703194534:user/release-keys` 与上游 `test-99` 内置值**完全一致**；
  - `test-96` 修复的 17.0.2.300 modem 保留内存（`dsm_partition_2_region`）与 Wi-Fi 热点信道切换崩溃问题均已包含。

---

## 内核特性（来自上游 6.18 移植 + 本仓库可选扩展）

### 上游原生内置（默认即有，无需额外开关）

- **内核底座**：Google ACK `android17-6.18-lts`（当前 6.18.70）+ LLVM 22 编译，开启 SELinux Enforcing。
- **驱动完整适配**：屏幕与亮度/AOD（一加 13 自己的显示驱动+扩展）、Adreno 830 GPU 调频（`msm-adreno-tz`）、硬编硬解与杜比视界、相机/闪光灯/人脸解锁、屏下指纹（FOD）、一加 13 自己的 Wi-Fi 驱动（`qcacld`）与基带数据、100W 有线快充（非原装线也可）与无线充电。
- **Root 与环境隐藏基础**：内置 KernelSU（可选分支）、**NoMount**（VFS 层文件重定向，替代挂载，减少挂载痕迹）、**fgetpriority**（防止应用通过 `getpriority`/`ioprio_get` 探测其他应用/root 管理器）、tmpfs `XATTR`/`ACL`（支持 Mountify 等元模块）。
- **性能与网络（`perf=true` 默认开启）**：
  - Oryon 核心专属 `-mcpu=oryon-1` 调优、热路径 `-O3`、AutoFDO 配置画像、6.19~7.x 热点路径 backports、SLUB sheaves、关闭 kCFI/KASAN/KFENCE/UBSAN 等高开销调试项（保留 PAC、BTI、栈保护）。
  - **ADIOS** 默认 IO 调度器、**BBRv3 + fq** 默认 TCP 拥塞控制（另含 CAKE/ETS）、**NEON 加速 LZ4**、f2fs ATGC 与 GC 调优。
  - **网络功能增强已默认内置**（`ipset`、`NETFILTER_XT_SET`、`addrtype`、IPv6 NAT/MASQUERADE、TTL/HL 修改等），本仓库额外将 `IP_SET_MAX` 提到 `65534`，并在 `/proc/config.gz` 中隐藏 `CONFIG_IP6_NF_NAT=y` 以避免部分 ROM 弹出「您的设备内部出现了问题」VINTF 提示。
  - 6.6 老脚本里的 Brutal 拥塞控制非主线算法，6.18 不再附带；`rekernel` 依赖一加 OKI 6.6 源码专有代码，ACK 6.18 中不存在，故一并去除。
  - **KPM（KPatch-Next）6.18 暂不支持，故不提供 `kpm_enable` 开关**：经实测，KPatch-Next 最新发布版 `0.13.5-2`（2026-01-20，内核适配止于 6.12）无法处理本 6.18.70 内核镜像（符号校验/重定位表查找失败）；根本原因是 Linux 6.18 把 `memblock_reserve` 改成了 `static __always_inline` 内联包装（真实实体符号改为 `__memblock_reserve`），而 KPatch-Next 的 `kptools` 和**设备端运行的 `kpimg` 本身**（`kernel/base/map.c`）都硬编码按 `"memblock_reserve"` 名字查找符号。因此即便绕过编译工具校验，开机时 `kpimg` 找不到符号也无法正常工作。需等待 KPatch-Next 上游完成 6.18 适配后再评估加入。

### 本仓库可选开关（云端 Run workflow 时可勾选）

- **防格基带保护 `baseband_guard`**（默认开启）：集成 `cctv18/Baseband-guard`（LSM 模块，已适配 6.18 的 `cred_security_struct` 等接口），阻止恶意脚本/程序对非白名单分区执行写入、`BLKDISCARD`/`BLKZEROOUT` 等破坏性 ioctl。默认放行 `boot`/`init_boot`（不影响 Kernel Flasher 刷内核），保护 `dtbo`、`vendor_boot`、`vbmeta`、`userdata`、`metadata`、`recovery` 等。
- **Droidspaces 容器 `droidspaces_enable`**（默认 `false`）：
  - `standard`：开启 `PID_NS`、`USER_NS`、`IPC_NS`、`SYSVIPC`（`IP_SET_MAX` 同步放大）、`POSIX_MQUEUE` 与 `NTSync`，并向 6.18 `kernel/pid.c` 移植 `oplus_bsp_midas` 容器 PID 查找哨兵保护（防止容器内 PID 查找返回 NULL 导致 `midas` 崩溃）。6.18 所有模块均由本仓库重编，无需 6.6 时代的 KABI `sysvipc` 补丁。
  - `extend`：在 `standard` 基础上额外开启虚拟蓝牙 HCI（`BT_HCIVHCI`）与 **Lindroid EVDI** 虚拟显示驱动（已做 6.18 DRM API 兼容适配；6.18 下仍属实验性，若上游 EVDI 源码出现新接口冲突，工作流会在编译阶段明确报错而非静默丢驱动，可退回 `standard`）。
- **启动诊断日志器 `logger`**（默认关闭）：开启后构建带 RAM 持久日志（固定 ramoops 地址跨重启保留）、60 秒未启动桌面自动转储阻塞任务、以及 panic/重启原地停住保留屏幕日志的救砖调试内核。

---

## 云端构建使用指南

1. 进入本仓库 **Actions** 页面。若为 fork 首次使用，点击 **“I understand my workflows, go ahead and enable them”** 启用工作流。
2. 左侧选择 **「一加13 6.18 内核云端构建」**（文件为 `.github/workflows/build.yml`）。
3. 点击右侧 **Run workflow**，按需选择参数后点击绿色 **Run workflow** 按钮。
4. 首次冷编译无缓存，耗时较长（上游超时上限设为 340 分钟）；热 ccache 缓存命中后上游约 35 分钟（需重编内核与 700+ 厂商驱动模块，比 6.6 单编 `Image` 慢属于正常现象）。
5. 构建流程完全继承上游质量门禁：
   - 内核与全部驱动编译后，自动执行 `test_ak3.sh` 在**两个模拟 boot 分区**（一个类似官方原版 boot、一个 `boot-full.img`）上真实刷入 AnyKernel3 zip，校验 kernel 已替换且 **boot 头与 AVB 属性/SPL 完全不变**；
   - 自动执行 `check_op15_fallback.sh` 检查是否有未经审查的一加 15 替代驱动混入；
   - 任何关键阶段失败都会导致工作流失败，**不会发布不完整的 Release**。
6. 全部通过后自动在 **Releases** 发布新版本（tag 以 `OP13-6.18-` 开头）：
   - **主刷机包**：`AnyKernel3_...zip`
   - **溯源与调试附件**：`kernel.config`（完整内核配置）、`pins.lock`（每个源码输入的精确 commit）、`ksu-info.txt`（内置 KSU 版本信息）。
   - 编译日志、模块文件列表等在 Actions 运行页的 **Artifacts**（`op13-618-debug-...`）中提供下载，保留 14 天。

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
  - 每天北京时间凌晨自动运行一次，也可手动运行。
  - 检查 `palazik/op13_kernel_6.18` 数字最大的 `test-NN` tag；若比根目录 `UPSTREAM_REF` 文件里的版本新，会自动推送 `sync/upstream-test-NN` 分支（只修改 `UPSTREAM_REF` 一行）并创建 Pull Request（正文附上上游 compare 链接和 Release Notes 链接）。
  - 若仓库默认不允许 `GITHUB_TOKEN` 创建 PR，会自动尝试推送分支并发布一条带「一键发起 PR 链接」的 Issue 提醒（不会反复刷屏）。想启用全自动 PR，可在 **Settings → Actions → General → Workflow permissions** 勾选 **Allow GitHub Actions to create and approve pull requests**。
  - **合并该 PR 到 `main`** 后，因为变更了 `UPSTREAM_REF` 文件，会自动触发一次云端构建（若因 GITHUB_TOKEN 权限未自动触发，手动运行一次 `build.yml` 即可）。
- **「清理仓库工作流」**（`clean_workflow.yml`）：按保留数量或天数清理历史 Actions 运行记录。
- **「清理编译缓存 (ccache)」**（`cleaner.yml`）：输入 `DELETE` 确认后清理 `ccache-*` 缓存（可选同时清理 `host-tools` 缓存），用于释放 GitHub 10 GB 缓存配额。

---

## 刷入与回退指南

### 安装 AnyKernel3 zip（推荐）

1. **备份**：刷机有风险，先用 Kernel Flasher 等工具备份好 `boot` 分区。
2. **手机已有 Root**：安装 [Kernel Flasher](https://github.com/capntrips/KernelFlasher/releases) 或 [Horizon Kernel Flasher](https://github.com/libxzr/HorizonKernelFlasher/releases)，选择下载好的 `AnyKernel3_....zip` 刷入当前活动槽位，重启手机。
3. **第三方 Recovery**：如有适配的 TWRP，可直接在 TWRP 中刷入 zip。

**这个 zip 做了什么**（由 CI 自动测试验证）：
- 解开你手机当前的 `boot` 分区镜像，把里面的 kernel 换成本内核（驱动层与所需启动参数已内嵌在 kernel 中），再原样重打包写回。
- **你的 boot 头部和 AVB footer 不变，因此安全补丁级别（SPL）始终跟你当前的 ROM 一致**。刷完想退回 6.6 官方内核，直接刷回官方原版 `boot.img` 即可，不会触发 keystore 降级锁死 `/data`。
- 当 zip 检测到当前刷入的是原版官方 boot（不含 6.18 字样）时，会自动把原版 boot 备份到 `Download/boot-stock_a.img`（或 `_b`），方便随时还原。

### Root 相关注意事项

- **官方 `ksu`（默认）**：安装官方 [KernelSU releases](https://github.com/tiann/KernelSU/releases) 或最新 CI 构建的管理器 App。
- **`bakasu`**：安装 [BakaSU](https://github.com/Baka-SU/BakaSU/releases) 管理器。
- **`ksunext`**：安装 [KernelSU-Next](https://github.com/KernelSU-Next/KernelSU-Next/releases) 管理器（本仓库使用官方 `KernelSU-Next/KernelSU-Next` 的 `dev` 分支源码，管理器签名按官方 KSUNext 默认配置）。
- **切换内核前检查旧 Root 方式**：如果你之前刷的是通过**修补 `init_boot`** 加载的 KernelSU 模块（LKM）版本（例如上游 test-78~88，或自己用 boot 修补工具往 `init_boot` 注入过 `kernelsu.ko`），刷本内核前**必须先刷回官方原版 `init_boot.img`**（可从上方的全量包/OTA 包提取，或使用上游 `tools/remote_payload.py` 单独下载），否则 KernelSU 会被加载两次导致异常。本内核 Root 已内置在 kernel 中，不依赖也不修改 `init_boot`。
- **模块挂载与隐藏**：内核已内置 **NoMount**、**fgetpriority** 和 tmpfs `XATTR`/`ACL`。本仓库**不带 SUSFS**，环境隐藏建议组合：
  - NoMount 方案：在 KernelSU 管理器中安装 NoMount 的 meta module（[NoMount releases](https://github.com/maxsteeel/nomount/releases)）；
  - 或其他元模块方案：[mountify](https://github.com/backslashxx/mountify)、[meta-overlayfs](https://github.com/KernelSU-Modules-Repo/meta-overlayfs)、hybrid mount 等，配合你常用的隐藏/环境模块使用。

### 关于 `boot-full.img` 与补丁级别（SPL）降级风险

- 上游从 `test-98` 起也只发布 AnyKernel3 zip，不直接发布 `boot-full.img`，原因正是：
  - `boot-full.img` 是完整 boot 镜像，带有上游固定的 AVB footer 属性（`security_patch=2026-12-01`）。`boot.img` 的补丁级别会被 bootloader 上报给 TEE/KeyMint。
  - 如果你的 ROM 补丁级别**低于** `2026-12-01`，一旦启动过这种带更高补丁级别的 `boot` 镜像，keystore 会升级记录该补丁级别；之后再刷回低补丁级别的官方原版 `boot` 时，keystore 会判定为「降级」，拒绝解锁 `/data` 并 boot-loop 进 recovery（此时**不要清 data**）。
- 因此本仓库 `release_boot_img` 默认关闭（Release 里只有 AK3 zip）。若你手动勾选发布了 `boot-full.img` 或曾刷过上游 `boot-full` test-92+：
  - 用上游 [`scripts/stock_boot.sh`](https://github.com/palazik/op13_kernel_6.18/blob/main/scripts/stock_boot.sh) 处理你的官方原版 `boot.img`：`bash scripts/stock_boot.sh boot.img`（需要 python3、curl、openssl），刷入它生成的 `boot-spl2026-12-01.img`（仍是原版 6.6 内核，只是 AVB 补丁级别对齐到 2026-12-01），然后再刷 AnyKernel3 zip。
  - 直接用 `fastboot boot boot-full.img`（单次从内存启动，不写入分区）测试则不会改变持久 keystore 记录（前提是不要刷写）。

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
│   ├── customize.py              # 用唯一锚点往上游 prep_common/config_gki/build_gki 脚本注入钩子（不动 build_bootimg.sh）
│   ├── setup_ksu.sh              # fetch.sh 后替换/选择内置 KernelSU 源码（ksu/bakasu/ksunext/none），更新 pins.lock
│   ├── extra_prep.sh             # 在 prep_common.sh 末尾调用 patch_kernel.py（避开上游 perf_tune.py 冲突）
│   ├── patch_kernel.py           # BBG 安装与 CONFIG_LSM 修改、Droidspaces pid.c/EVDI 移植、config.gz 显示隐藏
│   ├── extra_config.sh           # 在 config_gki.sh 的 olddefconfig 前用 scripts/config 写入额外配置、headers_install
│   ├── verify_config.sh          # 在 olddefconfig 后校验所有额外配置确实生效（防 Kconfig 静默丢弃）
│   └── patches/evdi_drm.patch    # Lindroid EVDI 驱动源码（extend 模式只提取新增文件，Kconfig/Makefile 用锚点插入）
└── .github/workflows/
    ├── build.yml                 # 云端 6.18 全量编译 + 驱动回退检查 + AK3 双镜像自测 + GitHub Release 发布
    ├── sync-upstream.yml         # 定时/手动检测 palazik 最新 test-NN tag 并发起同步 PR
    ├── clean_workflow.yml        # 清理历史 Actions 运行记录
    └── cleaner.yml               # 清理 ccache / host-tools 缓存
```

这种轻壳结构的好处是：**上游 palazik 仓库源码和它的构建脚本不进本仓库 git 历史**，每次构建时拉取指定 `UPSTREAM_REF` 后实时套用 `custom/` 钩子。因此上游日常迭代（修复 bug、升级 6.18 小版本、新增调优）不会产生 git 合并冲突；一旦上游改动导致我们的钩子锚点失效，`customize.py` 会在构建开始的前几秒明确报错中止，绝不会带病编译或静默跳过功能。

另一个工程细节：上游构建目录固定使用短路径 **`/tmp/op13`**（而非仓库默认的长工作目录嵌套路径）。因为 `qca_cld3_peach_v2` 等 qcacld Wi-Fi 驱动单个编译命令带有数百个 `-I` 路径，默认工作区路径过长会导致编译命令超过 Linux 单参数 128 KB 上限（`/bin/sh: Argument list too long`），短路径可彻底避免该问题。

---

## 鸣谢与许可证

- 核心 6.18 移植：[palazik/op13_kernel_6.18](https://github.com/palazik/op13_kernel_6.18)
- 移植基础与性能调优：[JiaqiLi404/android_kernel_618_for_sm8550](https://github.com/JiaqiLi404/android_kernel_618_for_sm8550)、[walunt236/op13_kernel_6.18](https://github.com/walunt236/op13_kernel_6.18)、[JlANBA/op13_kernel_6.18](https://github.com/JlANBA/op13_kernel_6.18) 与 Shaosu 的 [HMBird II 6.18](https://github.com/JlANBA/op13_hmbird_II_6.18)
- 内核与驱动源码：[Google ACK](https://android.googlesource.com/kernel/common)、[OnePlusOSS](https://github.com/OnePlusOSS)
- Root / 隐藏 / 扩展组件：[tiann/KernelSU](https://github.com/tiann/KernelSU)、[Baka-SU/BakaSU](https://github.com/Baka-SU/BakaSU)、[KernelSU-Next](https://github.com/KernelSU-Next/KernelSU-Next)、[maxsteeel/nomount](https://github.com/maxsteeel/nomount)、[aerath-stuff/fgetpriority](https://github.com/aerath-stuff/fgetpriority)、[cctv18/Baseband-guard](https://github.com/cctv18/Baseband-guard)、Lindroid EVDI、[osm0sis/AnyKernel3](https://github.com/osm0sis/AnyKernel3)
- 原 6.6 项目：[cctv18/oppo_oplus_realme_sm8750](https://github.com/cctv18/oppo_oplus_realme_sm8750)

本仓库脚本及上游 GPL-2.0 内核/驱动代码遵循 [GPL-2.0](LICENSE) 许可证发布。
