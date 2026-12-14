# 基于 cadkit-kernel 增加 SLDPRT 可编辑功能的评估

日期：2026-12-14  
评估对象：`D:/CT/cadkit-kernel` 与 `d:/CT/sw2sc-asm`  
结论口径：这里的“可编辑”指导入 SolidCraft 后能编辑草图/拉伸/圆角等历史特征，不是回写 `.sldprt`。

## 1. 结论

**技术上可行，但应做成独立的“可编辑导入”路径，不要直接把 cadkit-kernel 链进现有插件。**

可行性分级：

| 目标 | 评级 | 原因 |
|---|---|---|
| 从 `.sldprt` 得到可编辑特征树 | **中高** | cadkit 已有 `ck-sldprt` + `ck-swedit`，能把特征历史重建为 `ck-part` JSON |
| 在 SolidCraft 中编辑这些特征 | **中** | 需要写 `ck-part -> SolidCraft design` 适配层；两边特征模型相近但不完全一致 |
| 对真实零件普遍可用 | **中低** | 真实语料 91 件中 exact 32、fallback 58；31 件 fallback 只保住可编辑前缀 |
| 在现有 WASM 插件内直接集成 | **低** | 非 Send、`panic=abort`、体积/内存、版本不稳定；插件已经申请 1024 MiB |
| 编辑后回写 `.sldprt` | **不可行** | cadkit 全库没有 `.sldprt` writer；只能导出 STEP |

推荐路线：

> **Python/桌面侧新增 `sldprtHistory -> ck-part -> SolidCraft` 适配器，cadkit 通过 `ck-native` 的 JSON 接口运行；插件继续只做导入。**
>
> 先以“完整历史可编辑”或“前缀可编辑 + 剩余为导入体”两种结果交付，不承诺所有零件都可编辑。

## 2. cadkit-kernel 已经有什么

证据来自 `D:/CT/cadkit-kernel`：

- 27 个 Rust crate，全部 `0.1.0`、未发布；MIT OR Apache-2.0。  
  `Cargo.toml:1-3`、`crates/ck-core/Cargo.toml:3`、`README.md:112-115`
- `ck-sldprt`：读 OLE2（≤SW2014）和现代块容器（SW2015+），直接得到 Parasolid B-rep，不经 STEP。  
  `crates/ck-sldprt/src/lib.rs:1-10`、`docs/sldprt.md:29-65`
- `ck-swedit`：按特征树顺序，从最终体的面反读参数，生成 `ck-part` 特征历史，并 regen 验证。  
  `docs/sldprt-editable.md:3-37`、`crates/ck-swedit/src/lib.rs:469`
- `sldprtHistory` JSON 请求：`{ok, complete, part, outcome, read}`；`complete:true` 表示整条历史可编辑。  
  `crates/ck-wasm/src/engine.rs:572-610`、`crates/ck-server/src/lib.rs:78-84`
- 支持的 `ck-part` 特征：sketch / sketch3d / extrude / revolve / sphere / box / sweep / loft / fillet / chamfer / draft / shell / hole / helix / rib / lip / lpattern / cpattern / mirror / trimSurface / surfacePlanar / surfaceRevolve / knit / fill / insertPart / mate / plane / deleteBody。  
  `crates/ck-model/src/features/mod.rs:507-709`
- 几何能力：B-rep、NURBS、布尔、圆角/倒角、extrude/revolve/sweep/loft、草图约束求解、网格化、STEP 导入导出。  
  `crates/ck-topo/README.md:9-25`、`crates/ck-ops/README.md:47-73`、`crates/ck-model/README.md:10-11`、`crates/ck-io/README.md:67-82`

### 关键限制

- **没有 `.sldprt` 写出器**。全库没有 `exportSldprt` / `write_sldprt`。  
  只能把编辑结果导出 STEP（`crates/ck-io/README.md:21-33`）。
- **“可编辑”是启发式反读，不是原始历史对象图**。  
  真实语料 91 件：exact 32、fallback 58；31 件 fallback 保住可编辑前缀。  
  `docs/sldprt.md:332-351`
- **fallback 的语义是“前缀 + importBody 余量”**：前 k 步可编辑，第 k+1 步用文件原始体替代；编辑早期特征会打断后续。  
  `crates/ck-swedit/src/lib.rs:159-166`、`docs/sldprt-editable.md:32-37`
- **只读保存时的那一个配置**，其它 `Config-M-*` 忽略；不读曲面/线体/钣金展开/PMI，草图样条/文字/offset 曲线也不读。  
  `docs/sldprt.md:296-303`
- **验证成本高**：`rebuild_history` 用布尔对称差 + 面积 + bbox；loft 类每文件一分多钟。  
  `docs/sldprt-editable.md:32-33,123-124`
- **非 Send / 单线程**：`Rc` + `thread_local`；WASM 内单线程，release `panic=abort`。  
  `crates/ck-swedit/src/lib.rs:77`、`crates/ck-sldprt/src/lib.rs:177-179`、`Cargo.toml:16`
- **语料不在仓库**：两个 SW 语料都不可复现，只有 4 个 260 KB fixture。  
  `THIRD_PARTY.md:28`、`docs/sldprt.md:313`

## 3. 与现有 sw2sc-asm 的衔接点

当前 `sw2sc-asm` 已经有一条“可编辑”尝试：

- `solidcraft._feature_tree()` 只在**所有特征解码且 SolidCraft 重建匹配**时用原生特征替换导入实体；否则保留导入实体。  
  `sw2sc/solidcraft.py:794-851`
- `verify.fully_decoded()` 对 `tbd`、草图问题、import 体做门控；`verify.rebuild()` 会做候选搜索，失败就回退。  
  `sw2sc/verify.py:490-515,518-540`
- 插件侧目前只写 import 特征，不写原生特征树；`plugin/sw2sc-core/src/convert.rs` 的 part 路径以 `import` 为主。

因此 cadkit 的接入点很明确：

```text
.sldprt
  -> ck-native / sldprtHistory
  -> ck-part JSON
  -> sw2sc 适配器：ck-part features -> SolidCraft design features
  -> solidcraft-cli eval / compare
  -> 完整可编辑 or 前缀可编辑 + importBody
```

**不要**直接把 `ck-sldprt` / `ck-swedit` 加进 `sw2sc-core`：

- 0.1.0、无 semver，内部 API 会变；
- `Rc`/`thread_local` 与现有多线程/异步路径冲突；
- `panic=abort` 会污染 WASM 实例；
- 插件体积和内存会明显上升；
- 许可/署名需要额外处理（见 §5）。

## 4. `ck-part -> SolidCraft` 的映射工作量

| ck-part 特征 | SolidCraft 对应 | 难度 | 说明 |
|---|---|---|---|
| sketch | sketch | 中 | 点/线/弧/圆/约束语义接近；id、平面 frame、尺寸 offset 需要重映射 |
| extrude | boss/cut extrude | 低-中 | op、sketch、end、depth、flip、draft 基本一一对应 |
| revolve | revolve | 低-中 | 轴、角度、flip 对应 |
| fillet/chamfer | fillet/chamfer | 高 | ck-part 用持久面/边名与 pick point；SolidCraft 用边引用对象，需重新解析 |
| hole | hole | 中-高 | 标准/尺寸/沉头参数接近；孔组与草图关系要重建 |
| shell/draft | shell/draft | 中-高 | 面引用与中性面需要映射 |
| lpattern/cpattern/mirror | 对应 pattern/mirror | 中 | ck-part 方向/轴是世界轴；SolidCraft 选择语义不同 |
| loft/sweep | loft/sweep | 高 | 两边都有覆盖缺口；ck-part 只支持部分截面/路径 |
| importBody | import | 中 | ck-part 用 base64 原始 `.sldprt`；SolidCraft 需要 STEP。需用 ck-io 或 sw2sc 现有几何转 STEP |
| trimSurface/knit/fill/insertPart/mate | 部分无对应 | 高 | 可先跳过/降级为 importBody |

### 必须新增的适配工作

1. **文档骨架**：`format`、`components`、`occurrences`、`next_id`、`params` 对齐 SolidCraft。
2. **特征 id/名称**：ck-part 的 `F1`/`F2` 与 SolidCraft 的 feature id 重编号；保留原名称供 UI 显示。
3. **草图平面/坐标系**：ck-part 的 `std`/`frame` 平面要转成 SolidCraft 的 plane 引用；注意 SolidWorks Y-up 与 SolidCraft 全局 up axis。
4. **引用解析**：圆角/倒角/抽壳的面/边选择要从 ck-part 的持久名/pick point 转成 SolidCraft 的 edge/face 对象。
5. **importBody 余量**：把 ck-part `blob`（sldprt）转成 STEP import 特征；或直接用 sw2sc 现有的 `geometry.part_to_step`。
6. **验证**：每个候选设计都用 `solidcraft-cli eval` 与原始实体做体积/面积/bbox/对称差；不匹配就回退。
7. **配置**：ck-swedit 只读保存配置；多配置零件需要逐配置历史或只对活动配置提供可编辑。

## 5. 许可与 clean-room

cadkit 是 MIT OR Apache-2.0，但 `ck-sldprt` 的 SLDPRT 读取器有明确来源：

- `xt/container/ir/build.rs` ← BlinkingSun/sldprt2step（Apache-2.0），需保留 `NOTICE-sldprt2step`。
- 容器格式事实 ← blussyya/sldprt-format-research（MIT）。
- implode/老档/mates ← mitcad/Mitcad（MIT，仅事实）。
- 块框架描述 ← cadmpeg（文档 CC-BY-4.0，需署名）。
- `sketch.rs` / `sldprt-sketch.md` ← `bobthecooldad/sw2sc`（MIT，只读、未运行、未抄代码）。

`THIRD_PARTY.md:23-31`、`docs/sldprt-sketch.md:14`

如果 `sw2sc-asm` 就是 `bobthecooldad/sw2sc`，集成前必须把两边的 clean-room 记录、署名和 NOTICE 对齐；这不是技术问题，但会阻塞发布。

## 6. 推荐方案与工期

### 方案 A（推荐）：独立可编辑导入服务

```text
sw2sc CLI / GUI
  -> ck-native HTTP (127.0.0.1, token)
  -> sldprtHistory
  -> ck-part
  -> Python adapter
  -> SolidCraft design
  -> solidcraft-cli 验证
```

优点：

- 不把 0.1.0、非 Send、`panic=abort` 的 kernel 链进主程序；
- 崩溃只影响独立服务；
- 可以先在 Python/桌面交付，不改插件。

缺点：

- 需要启动/管理一个本地服务；
- 不能直接在 SolidCraft 插件里用。

### 方案 B：Rust 直接 link

只适合做实验：

- 编译进 `sw2sc-core` 或单独的 Rust CLI；
- 需要处理 `Rc`、`thread_local`、`panic=abort`、WASM 体积/内存；
- 不建议作为第一版。

### 方案 C：插件内嵌 ck-wasm

风险最高：

- 两个 WASM 模块的 ABI/内存/错误边界；
- 插件已经申请 1024 MiB；
- kernel release 使用 `panic=abort`，一个坏拓扑会 trap；
- 不建议在 POC 前投入。

### 工期粗估（1 名熟悉两边的工程师）

| 阶段 | 工作 | 估计 |
|---|---|---|
| POC | 1-2 个零件，`sldprtHistory -> ck-part -> SolidCraft`，跑通 1 个完整历史 | 1-2 周 |
| 适配器 MVP | sketch/extrude/revolve/fillet/chamfer/importBody，10-20 个零件 | 3-4 周 |
| 语料硬化 | 真实语料，fallback/prefix、错误提示、配置、验证 | 6-10 周 |
| 插件/桌面集成 | 服务管理、UI、日志、打包 | 2-4 周 |
| **合计** | 桌面可编辑路径 | **约 2-4 个月** |
| 插件内嵌 | 额外 | **+4-8 周，且风险高** |

## 7. Go / No-Go 门槛

建议先做一个 2 周 POC，满足以下条件才继续：

1. 至少 1 个真实零件 `complete:true`，且 `ck-part` 转 SolidCraft 后 `solidcraft-cli eval` 与原始实体体积/面积/bbox 一致。
2. 至少 1 个 fallback 零件能正确显示“前 k 步可编辑 + 第 k+1 步 importBody”。
3. 适配器不修改原始 `.sldprt`，不依赖 SolidWorks 安装。
4. 许可/NOTICE/clean-room 记录能通过项目检查。
5. 真实语料上 exact + 可编辑前缀比例达到可接受阈值（建议 ≥70%），且没有“重建出错误实体”的情况。

达不到就只保留“只读导入 + 原生特征树尽力而为”，不要把可编辑作为承诺。

## 8. 最终建议

**做，但限定范围：**

- 先做 Python/桌面侧的 `sldprtHistory -> ck-part -> SolidCraft` 适配器；
- 以 `complete` 和 `prefix` 两种结果交付，UI 明确标出“此后为导入体”；
- 插件继续只做 import，不把 cadkit 链进 WASM；
- 不承诺回写 `.sldprt`，只承诺编辑后导出 STEP；
- 先拿 10-20 个真实零件测覆盖率，再决定是否投入完整语料硬化。

如果目标只是“导入后能改几个尺寸”，这条路的收益很高；如果目标是“所有 SLDPRT 都完整可编辑并回写 SolidWorks”，以 cadkit 当前状态（32/91 exact、无 writer）不建议承诺。
