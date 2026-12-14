# sw2sc-asm 交接文档

日期：2026-12-14  
分支：`feature/asm-import`  
最新提交：`4a611a6 Remove SolidWorks COM dependency from config import`  
工作区：已跟踪文件干净；有 4 个未提交的新文件（见 §9）。

---

## 1. 交接摘要

这个仓库做两件事：

1. **Python 转换器**：把 SolidWorks `.sldprt/.sldasm` 转成 SolidCraft `.solidcraft` 设计 JSON。  
   支持零件/装配、配置、链接、原生特征树重建、vault、GUI、survey。
2. **Rust WASM 插件**：在 SolidCraft 里直接打开 `.sldprt/.sldasm`，输出一个 SolidCraft 设计。  
   插件只做 importer，不写原生特征树；几何以 STEP 文本内嵌。

当前最重要的事实：

- **插件运行时不依赖 SolidWorks COM**，仓库里没有 COM 代码。
- 逐配置显隐/子件配置来自可选的离线 sidecar `<assembly>.SLDASM.configs.json`；没有 sidecar 时退化为同名配置匹配 + 文件内 `swHidden/swSuppressed`。
- Python 完整测试：**208 项通过，40 skipped**。
- 插件已编译：`plugin/sw2sc.zip`，`plugin check` 为 **0 error / 1 warning**（申请 1024 MiB，超过默认 128 MiB）。
- R2 POC 已跑通：cadkit 的 `ck-part` 原生特征可以直接转成 SolidCraft 原生特征，不经过 STEP；但只是 POC，未接入主路径。

---

## 2. 当前架构

### 2.1 Python 路径

```text
.sldprt/.sldasm
  -> sw2sc/model.py         文档、配置、装配树
  -> sw2sc/features.py      SolidWorks 特征/草图读取
  -> sw2sc/geometry.py      Parasolid -> STEP
  -> sw2sc/solidcraft.py    SolidCraft 设计 JSON
  -> sw2sc/verify.py        候选搜索/重建验证
  -> sw2sc/vault.py         整套目录导入 + 链接
  -> sw2sc/gui.py           本地 GUI
```

关键文件：

| 文件 | 作用 |
|---|---|
| `sw2sc/solidcraft.py` | 主转换；配置表、逐实例显隐、拆分组件、链接子装配 |
| `sw2sc/verify.py` | 重建搜索、前缀剪枝、候选验证 |
| `sw2sc/features.py` | 特征/草图/配置读取 |
| `sw2sc/geometry.py` | 按配置选实体，Parasolid -> STEP |
| `sw2sc/vault.py` | 整目录导入、链接设计 |
| `sw2sc/gui.py` | GUI 服务/页面 |
| `tests/test_converter.py` | 主回归；含配置、链接、GUI 测试 |
| `tests/test_parallel_checks.py` | 并行 triage 测试 |

### 2.2 Rust 插件

```text
SolidCraft plugin
  -> plugin/sw2sc-core/src/convert.rs
  -> .solidcraft JSON（import 特征 + 内嵌 STEP）
```

关键文件：

| 文件 | 作用 |
|---|---|
| `plugin/sw2sc-core/src/convert.rs` | 零件/装配转换、配置表、sidecar、逐实例显隐 |
| `plugin/sw2sc-core/src/search.rs` | 重建搜索、前缀剪枝 |
| `plugin/sw2sc-core/src/step.rs` | 按配置读实体、STEP 转换 |
| `plugin/sw2sc-core/src/features/read.rs` | 按配置读特征流 |
| `plugin/build.ps1` | 编译 wasm + 打包 `sw2sc.zip` |
| `plugin/sw2sc-core/examples/convert_asm.rs` | 装配转换示例 |

### 2.3 配置 sidecar

格式（`<assembly>.SLDASM.configs.json`）：

```json
{
  "configs": {
    "4102E": {
      "动簧组件.sldasm": {"file": "动簧组件.SLDASM", "config": "4102E", "state": "normal"}
    }
  },
  "assemblies": {
    "动簧组件.sldasm": {
      "4102E": {
        "动簧片.sldprt": {"file": "动簧片.SLDPRT", "config": "4102EA-装配", "state": "normal"}
      }
    }
  },
  "visibility": {
    "4102E": {"PIN:1": true, "PIN:2": false, "外壳:1": false}
  }
}
```

- `configs`：顶层装配每个配置的子件配置/抑制状态。
- `assemblies`：所有父装配（含嵌套子装配）的逐配置映射。
- `visibility`：顶层实例的逐配置显隐；显隐变化的实例会被拆成独立组件 + 独立 import 特征 + suppress 列。
- 生成工具：`tools/config_map.py`（普通 CSV -> sidecar，不调用 SolidWorks）。
- **没有自动从 `.SLDASM` 解码逐配置 hidden 的工具**；`visibility` 需要外部提供。这是当前最大缺口。

### 2.4 R2 POC

新增：

- `tools/ckpart_to_solidcraft.py`：`ck-part -> SolidCraft` 最小适配器。
- `r2-poc-report.md`：POC 结果。
- cadkit 外部仓库临时示例：`D:/CT/cadkit-kernel/crates/ck-swedit/examples/history.rs`（生成 `ck-part`）。

已验证样本：`sw2022_cube_hole_5mm.sldprt`

- cadkit：`prefix=0`、`exact=true`、`close=true`、5 个特征。
- SolidCraft：`1 body`、体积 `803.650459150638 mm³`、0 个时间线错误。
- 与 STEP import 路径体积完全一致。

POC 支持：sketch（点/线/圆/部分约束）、extrude（add/cut、blind/through）、offset plane、自动闭合轮廓环。  
**未接入主转换路径**，只是独立工具。

---

## 3. 当前已验证的行为

### 装配配置/显隐

- 顶层实例显隐与 SolidWorks 实测基线一致（之前用 COM 测过；COM 工具已删除）。
- 外壳：`默认/4102E/铆动簧` 隐藏，`4102E双脚/铆触点` 显示。
- PIN：`4102E` 三根全显示；`4102E双脚` 隐藏 `PIN:2`；`默认/铆动簧/铆触点` 隐藏 `PIN:3`。
- `NO静簧组件`：`4102E/4102E双脚/铆动簧` 隐藏。
- `4102EA NO静簧`：`默认/铆动簧/铆触点` 隐藏。
- 内核实体数：`默认 14 / 4102E 15 / 4102E双脚 16 / 铆动簧 10 / 铆触点 14`。
- Python/Rust 配置表 13 列、单元格一致。

### 缺失配置实体

`4102A-铆触点装配` 在 SolidWorks 文件里没有保存实体；当前回退到 `4102A-铆触点图纸`。  
如果找不到 `图纸` twin，再回退到第一个实体。

### 测试/构建

```powershell
cd d:/CT/sw2sc-asm
python -m unittest discover -s tests
# 208 tests, OK (skipped=40)

cd plugin
cargo test --release -p sw2sc-core
powershell -NoProfile -File build.ps1
& 'D:\Program Files\SolidCraft\solidcraft-cli.exe' plugin check sw2sc.zip
# 0 error, 1 warning (1024 MiB)
```

GUI 测试使用 `ProxyHandler({})` 绕过 Windows 机器级代理；不要再改回直接 `urlopen`。  
`part_runner` 对控制台编码做了替换，避免 GBK 下的 `ϵ` 崩溃。

---

## 4. 关键设计决策

1. **不把 cadkit kernel 链进插件**  
   cadkit 0.1.0、非 Send、`panic=abort`、体积/内存大；插件已申请 1024 MiB。  
   R2 应走独立 Rust CLI/服务，不要直接嵌 WASM。

2. **没有 STEP 的 fallback 不成立**  
   SolidCraft 设计格式只接受 import STEP，不接受原始 B-rep。  
   cadkit 的 `importBody` 是 sldprt blob，SolidCraft 不认。  
   所以“完全不用 STEP”只能覆盖完整原生特征；fallback 必须 STEP 或接受几何缺失。

3. **配置 sidecar 是离线契约**  
   插件运行时不读 SolidWorks；sidecar 是纯 JSON。  
   没有 sidecar 时不要假装能还原精确显隐。

4. **显隐变化的实例要拆分组件**  
   SolidCraft 配置表按 feature suppress，不按 occurrence。  
   所以 `PIN:2`/`PIN:3` 这类要拆成独立 component/import feature，再写 suppress 列。

5. **前缀剪枝是保守的**  
   `verify._prefix_state` / Rust `prefix_state` 只在“明确没有候选改变实体”时标记死前缀；不要为了速度把下游递归失败也标死。

---

## 5. 已知限制/坑

- **没有自动离线 hidden 解码**：`ThirdPtyStore/VisualStates` 尚未完全解码；`visibility` 需要外部 sidecar。  
  不要声称“新装配无需 sidecar 也能精确显隐”。
- **R2 覆盖率**：cadkit 真实语料 91 件中 exact 32、fallback 58；31 件只保住前缀。  
  不能承诺所有 SLDPRT 完整可编辑。
- **没有 SLDPRT writer**：只能导出 STEP，不能回写 `.sldprt`。
- **多配置**：cadkit 只读保存配置；SolidCraft 配置表需要另外处理。
- **插件内存**：1024 MiB 警告是预期；手动安装需提高 Max plugin memory。
- **私有夹具**：`%USERPROFILE%\.sw2sc-private` 不存在时只跑内置测试，40 skipped 是正常的。
- **SolidWorks COM**：仓库中已删除；不要重新引入 `sw_pin_vis.cs` / `config_visibility.py`。
- **cadkit 外部示例**：`D:/CT/cadkit-kernel/crates/ck-swedit/examples/history.rs` 是 POC 临时文件，不在本仓库；如果不想污染 cadkit，可删除或移到独立工具仓库。
- **R2 适配器当前只支持 POC 子集**：不要直接用于生产。

---

## 6. 未提交文件

当前 `git status` 只有以下 untracked：

```text
?? HANDOFF.md
?? editable-sldprt-cadkit-assessment.md
?? pure-rust-solidcraft-assessment.md
?? r2-poc-report.md
?? tools/ckpart_to_solidcraft.py
```

这些是交接/评估/POC 产物，尚未提交、未推送。交接前建议：

```powershell
git add HANDOFF.md editable-sldprt-cadkit-assessment.md pure-rust-solidcraft-assessment.md r2-poc-report.md tools/ckpart_to_solidcraft.py
git commit -m "Add handoff and R2 POC assessment"
```

---

## 7. 建议的下一步优先级

### P0：先把离线显隐做完整

- 解码 `ThirdPtyStore/VisualStates`，或提供离线 sidecar 生成器；
- 目标：没有 SolidWorks 也能为新装配生成 `visibility`；
- 用当前已知的五配置基线做回归（外壳/PIN/NO/NC/4102EA）。

### P1：R2 适配器扩面

- fillet/chamfer 面边引用；
- 更多约束（相切、同心、距离、角度）；
- hole/shell/draft/pattern/mirror；
- `importBody` 余量 -> STEP 或明确提示；
- 10-20 个真实零件覆盖率统计。

### P2：R2 迁到 Rust

- 独立 Rust CLI 调 `ck-sldprt`/`ck-swedit`；
- 输出 `.solidcraft` 原生特征；
- 不要直接链进插件，先做独立进程/服务。

### P3：纯 Rust R1（可选）

- 如果只要“不生成 `.step` 文件”，R1 就够：Rust 读 SLDPRT/装配，STEP 文本内嵌 `.solidcraft`；
- 不要为此重写 GUI/vault/survey。

---

## 8. 常用命令

```powershell
# Python 测试
cd d:/CT/sw2sc-asm
python -m unittest discover -s tests

# Rust 核心测试
cd plugin
cargo test --release -p sw2sc-core

# 编译插件
cd plugin
powershell -NoProfile -File build.ps1
& 'D:\Program Files\SolidCraft\solidcraft-cli.exe' plugin check sw2sc.zip

# vault 链接/几何检查
cd d:/CT/sw2sc-asm
python plugin/tools/check_vault_links.py "plugin/package/sw2sc/tests" --cli "D:\Program Files\SolidCraft\solidcraft-cli.exe" --compare

# R2 POC
cd D:/CT/cadkit-kernel
cargo run --profile fast -p ck-swedit --example history -- `
  crates/ck-sldprt/tests/fixtures/sw2022_cube_hole_5mm.sldprt `
  "$env:TEMP\cube_hole.ckpart"

cd d:/CT/sw2sc-asm
python tools/ckpart_to_solidcraft.py `
  'D:\CT\cadkit-kernel\crates\ck-sldprt\tests\fixtures\sw2022_cube_hole_5mm.sldprt' `
  "$env:TEMP\cube_hole.ckpart" "$env:TEMP\cube_native.solidcraft"

& 'D:\Program Files\SolidCraft\solidcraft-cli.exe' eval "$env:TEMP\cube_native.solidcraft"
```

推送（本机环境）：

```powershell
git -c http.sslVerify=false -c http.proxy=http://127.0.0.1:26561 push
```

这是本机代理的临时命令，不要把 `sslVerify`/proxy 写进 git config。

---

## 9. 交接检查清单

- [ ] 分支/提交：`feature/asm-import` @ `4a611a6`
- [ ] 工作区：5 个 untracked 文件，按需提交
- [ ] 插件：`plugin/sw2sc.zip` 已编译，0 error / 1 memory warning
- [ ] 测试：208 pass / 40 skipped
- [ ] 不引入 SolidWorks COM
- [ ] sidecar 缺失时明确告知用户“显隐为近似”
- [ ] R2 只作为 POC，不要承诺完整可编辑
- [ ] cadkit 外部示例是否保留，先确认

---

## 10. 一句话交接

**主转换路径已经可用且不依赖 SolidWorks COM；精确装配显隐依赖离线 sidecar。R2 已证明 cadkit 特征历史能驱动 SolidCraft 原生特征，但覆盖率/适配器还不足以产品化。**
