# 纯 Rust 实现并直接保存为 SolidCraft 文件的可行性评估

日期：2026-12-14  
范围：`d:/CT/sw2sc-asm` 当前 Python + Rust 插件架构，以及 `D:/CT/cadkit-kernel` 作为 Rust 几何/特征来源。  
问题：改成纯 Rust，直接写 `.solidcraft`，不再写 `.step`，是否可行？

## 1. 先澄清三种“保存为 SolidCraft，不要 STEP”

这三件事的可行性完全不同：

| 方案 | 含义 | 可行性 |
|---|---|---|
| **A. 纯 Rust 写 `.solidcraft`，内部仍嵌入 STEP 文本** | 不在磁盘上生成 `.step` 文件；设计文件里的 import 特征仍保存 STEP 文本 | **高**，现有插件已经是这个形态 |
| **B. 纯 Rust 写 `.solidcraft`，用原生特征（sketch/extrude/fillet…），完全不用 STEP** | 设计可编辑，几何由 SolidCraft 特征重建 | **中低**，取决于 cadkit 特征历史覆盖率和 `ck-part -> SolidCraft` 适配 |
| **C. 纯 Rust 把 B-rep 直接写进 `.solidcraft`** | 设计文件里直接放 Parasolid/B-rep，不经 STEP、不经特征 | **当前不可行**，SolidCraft 设计格式没有暴露原始 B-rep import 特征 |

当前 `sw2sc` 的输出其实**已经是 `.solidcraft` JSON**，不是 `.step` 文件；STEP 只是 import 特征里的几何载荷。  
所以如果目标只是“不要中间 `.step` 文件”，A 已经成立；如果目标是“完全不要 STEP 表示”，必须走 B，或让 SolidCraft 上游增加 C。

## 2. 结论

**纯 Rust 写 `.solidcraft` 是可行的；纯 Rust + 完全不用 STEP 也可行，但只对 cadkit 能完整重建特征历史的零件成立，不能作为普遍承诺。**

分级：

| 目标 | 评级 | 结论 |
|---|---|---|
| 纯 Rust 输出 `.solidcraft`（STEP 内嵌） | **高** | 插件已有 Rust 设计 JSON 写入器，补几何/装配/配置即可 |
| 纯 Rust + 原生特征，完整历史 | **中** | cadkit `sldprtHistory` 能给出 `ck-part`，但需要适配层 |
| 纯 Rust + 原生特征，真实零件普遍可用 | **中低** | cadkit 真实语料 91 件中 exact 32、fallback 58；31 件只保住前缀 |
| 纯 Rust + 无 STEP 的 fallback | **低** | fallback 需要 `importBody`；SolidCraft 没有原始 B-rep import，只能回退到 STEP 或丢失几何 |
| 纯 Rust 重写整个 Python 应用（GUI/vault/survey/tests） | **低** | Python 约 19k 行，核心转换约 13k 行；收益不成比例 |

## 3. SolidCraft 设计格式的限制

现有证据：

- `sw2sc/solidcraft.py` 的 import 特征写的是 `"type": "import", "step": "<STEP text>"`；没有 B-rep 字段。  
  `sw2sc/solidcraft.py:640-660`
- `solidcraft-cli commands --id file.import` 的说明是“用已安装的 importer 插件打开文件，生成新设计”，不是把 B-rep 直接塞进设计。  
- SolidCraft 的设计保存（`file.save`）可以保存 container/json 和 evaluated model cache，但 cache 不是可编辑的源表示；设计仍需要特征来重建。
- 原生特征类型（sketch/extrude/revolve/fillet/chamfer/hole/pattern/mirror 等）是 SolidCraft 设计 JSON 的一等公民；这是 B 方案唯一不依赖 STEP 的路径。

**因此：**

- A：Rust 直接写 `features: [{type:"import", step:"..."}]`，可行。
- B：Rust 写原生特征，可行但需要适配和覆盖率。
- C：Rust 写 `{type:"brep", ...}`，当前宿主不认；需要 SolidCraft 上游改动。

## 4. 纯 Rust 的两种落地架构

### 方案 R1：Rust 转换器 + STEP 内嵌（推荐先做）

```text
.sldprt/.sldasm
  -> Rust reader (cadkit ck-sldprt 或现有 plugin 解析)
  -> B-rep / assembly
  -> STEP text（内存中）
  -> .solidcraft JSON import feature
```

- 不生成磁盘 `.step` 文件；
- 设计仍不可编辑（只有 import 体）；
- 但能复用现有 SolidCraft 导入路径，风险最低；
- 适合先替换 Python 的几何转换与装配输出，保留 Python 的 vault/GUI/测试。

**可行性：高。** 现有插件 `plugin/sw2sc-core/src/convert.rs` 已经用 Rust 写 `.solidcraft` JSON，只是几何来自 Python 生成的 STEP 文本；把几何源换成 cadkit 或 Rust reader 即可。

### 方案 R2：Rust 转换器 + cadkit `sldprtHistory` + 原生特征

```text
.sldprt
  -> ck-native / sldprtHistory
  -> ck-part JSON (features)
  -> ck-part -> SolidCraft feature adapter
  -> .solidcraft JSON
```

- `complete:true`：整条历史可编辑；
- `prefix>0`：前 k 步可编辑，剩余用 `importBody`；
- 但 SolidCraft 不认 `importBody` 的 sldprt blob，需要把余量转成 STEP import 特征，或只保留前缀并接受几何缺失。

**可行性：中。** 关键不在 Rust，而在 `ck-part -> SolidCraft` 适配和 cadkit 覆盖率。

### 方案 R3：Rust 直接写 B-rep

需要 SolidCraft 上游新增原始 B-rep import 特征（或 `.sc` 容器的 body cache 成为可编辑源）。  
**当前不可行**；不要按这个方向排期。

## 5. `ck-part -> SolidCraft` 的适配工作

| ck-part | SolidCraft | 难度 |
|---|---|---|
| sketch | sketch | 中：点/线/弧/圆/约束接近，id/平面 frame/尺寸 offset 要重映射 |
| extrude / revolve | extrude / revolve | 低-中 |
| fillet / chamfer | fillet / chamfer | 高：ck-part 用持久面/边名 + pick point；SolidCraft 用边引用对象 |
| hole / shell / draft | 对应特征 | 中-高：面引用和标准参数要映射 |
| lpattern / cpattern / mirror | 对应特征 | 中：方向/轴/seed 语义不同 |
| loft / sweep | 对应特征 | 高：两边都有覆盖缺口 |
| importBody | import STEP | 中：ck-part blob 是 sldprt，SolidCraft 只认 STEP；需要 ck-io 导出或 sw2sc 现有转换 |
| trimSurface / knit / fill / insertPart / mate | 部分无对应 | 高：先降级或跳过 |

此外还要处理：

- 特征 id/名称重编号；
- SolidWorks Y-up 与 SolidCraft 全局 up axis；
- 单位（cadkit `ck-part` 用 mm，SolidCraft 也是 mm，但草图/尺寸表达式不同）；
- 面/边持久命名；
- 每个候选设计用 `solidcraft-cli eval` 验证体积/面积/bbox/对称差；
- 多配置：cadkit 只读保存配置，SolidCraft 配置表需要另外处理。

## 6. 纯 Rust 重写的范围

当前规模：

| 部分 | 规模 |
|---|---|
| Python `sw2sc` + `tools` + `tests` | 76 文件，约 19,094 行 |
| Rust 插件 `sw2sc-core` + `sw2sc-plugin` | 24 文件，约 17,904 行 |

Python 核心转换相关（不含 GUI/测试）：

- `sketchread.py` 2,075
- `design.py` 1,736
- `verify.py` 1,371
- `xtgeom.py` 1,130
- `features.py` 1,008
- `solidcraft.py` 798
- `solidevidence.py` 514
- `workflow.py` 396
- `vault.py` 388
- 其余几何/STEP/装配约 2,500

**只重写转换核心**：约 10-13k 行 Python 逻辑要迁到 Rust，且要补齐 SolidCraft 特征重建/搜索、装配链接、配置、vault 路径。  
**重写整个应用**：还包括 GUI、测试、survey、发布工具，约 19k 行；不建议。

## 7. 工期粗估（1 名熟悉两边的工程师）

| 阶段 | 内容 | 估计 |
|---|---|---|
| R1 MVP | Rust 读 SLDPRT/装配，STEP 内嵌，写 `.solidcraft`，保留 Python vault/GUI | 3-5 周 |
| R1 生产化 | 装配、配置、链接、错误报告、回归 | 6-10 周 |
| R2 POC | `sldprtHistory -> ck-part -> SolidCraft`，1-2 个零件 | 1-2 周 |
| R2 适配器 | sketch/extrude/revolve/fillet/chamfer/importBody，10-20 零件 | 4-6 周 |
| R2 语料硬化 | 真实语料、prefix/fallback、UI 提示 | 8-12 周 |
| 全应用纯 Rust | GUI/vault/tests 全部迁移 | 额外 3-6 个月，不建议 |

**推荐先做 R1，再决定是否做 R2。**  
如果目标只是“不要生成 `.step` 文件”，R1 就够；如果目标是“设计可编辑”，R2 才够，但要接受 cadkit 覆盖率。

## 8. 关键风险

1. **无 STEP 的 fallback 不成立**：SolidCraft 没有原始 B-rep import；cadkit 的 `importBody` 是 sldprt blob，SolidCraft 只认 STEP。要么保留 STEP 内嵌，要么只保留可编辑前缀并接受几何缺失。
2. **cadkit 覆盖率**：真实语料 91 件 exact 32、fallback 58；31 件只保住前缀。不能承诺“所有 SLDPRT 可编辑”。
3. **特征映射成本**：圆角/倒角/抽壳的面边引用是最大工作量，不是简单 JSON 字段改名。
4. **多配置**：cadkit 只读保存配置；SolidCraft 配置表需要另做，当前装配路径用实例自身的配置名加同名回退，不再有 sidecar。
5. **Rust 生态/许可**：cadkit 0.1.0、非 Send、`panic=abort`；SLDPRT reader 有 sldprt2step/cadmpeg/sw2sc 署名要求。
6. **重写成本**：Python 核心 10-13k 行；纯 Rust 全量重写会拖慢现有修复节奏。
7. **宿主限制**：SolidCraft 的 import 特征只接受 STEP 文本；没有 B-rep 字段，除非上游改格式。

## 9. 建议

**分两步：**

1. **先做 R1：纯 Rust 转换器 + `.solidcraft` 内嵌 STEP。**  
   目标：不生成 `.step` 文件，保持当前几何/装配/配置行为，插件和 CLI 共用 Rust 核心。  
   这是低风险、可交付的“纯 Rust 保存为 SolidCraft”。

2. **再评估 R2：cadkit `sldprtHistory` + 原生特征。**  
   只对 `complete:true` 或可验证前缀的零件启用；fallback 仍用 STEP import。  
   不要承诺“无 STEP 的完整可编辑”，除非 SolidCraft 增加原始 B-rep import。

**Go/No-Go 门槛（R2）：**

- 1 个真实零件完整历史 → `ck-part -> SolidCraft` → 内核体积/面积/bbox 一致；
- 1 个 fallback 零件能正确显示“前缀可编辑 + 余量 import”；
- 10-20 个真实零件中 exact + 可编辑前缀 ≥70%，且没有重建出错误实体；
- 许可/NOTICE/clean-room 通过。

达不到就停在 R1：纯 Rust 输出 `.solidcraft`，但几何仍以 STEP 文本内嵌。这样“不生成 `.step` 文件”成立，“完全不用 STEP”不成立。
