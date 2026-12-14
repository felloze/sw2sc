# 剩余项目修复可行性评估

日期：2026-12-14  
范围：`ROADMAP.md` 中的 TBD / In progress 条目，以及 `ISSUES.md` 中尚未进入路线图的 open 项。  
基准：当前未提交工作树；文档、代码和本地样本均按这一状态核对。本报告不改代码。

> **第 0 步执行结果（2026-12-14）**：F-046 已核实为 parity 未统一——Python 仍用 `_tagged_faces` 的保存实体面证据，Rust 在 honesty revert 后把 `draft`/`moveface` 标为 TBD；`ISSUES.md`、`ROADMAP.md`、`CHANGELOG.md` 和工作日志已更正，F-046 回到 in progress。B-028/F-038 未找到本地 owner 分支，按可认领 TBD 处理。F-035 与 CTC03/05 已明确为 reader 完成 / 重建搜索剩余，不再重复立题。

> **第一步进展**：内容级死前缀剪枝已在 Python 与 Rust 实现；状态包含已构建特征的选择、面选择、草图平面和约束/松弛通道，而不只是平面集合。双语言合成测试通过；真实超时样本不在本机，暂不声明加速数字。F-035、VarFillet 和 F-011 仍待做。

> **F-007/F-013 装配部分进展**：装配现在会按同名配置切换零件的实体。随后参考 Suliu 的 C# `swbom.exe` 生成 BOM sidecar，装配已能按每个配置的真实子配置和抑制状态切换；Python/Rust 列一致，内核五行实体数分别为 19/17/17/12/19。嵌套子装配内部的子配置也已通过 sidecar 的 `assemblies` 映射传播：链接子装配按父配置合成不同 STEP。Python/Rust 十列完全一致，五行实体数 19/17/17/12/19。

## 1. 结论摘要

剩余项不是同一种“待修 bug”，按瓶颈可分为四类：

1. **机制已具备、只差逐类推进**：尺寸/关系保留（B-028/F-038）、部分圆角/倒角（F-032/F-044）、3D 草图（F-006/F-036）、拉伸结束条件（F-035）、重建前缀剪枝。这些项双语言入口、诊断工具和合成测试基本齐全，可行性最高。
2. **规则未在文件中归纳，或被证明缺数据**：F-047 的单点弧另一端在文件中确实不存在；split/curve pattern 只确认过一种布局；B-020 的真圆心无点记录；批量剩余尺寸落在“无可读记录”集合。继续猜测会违反项目的诚实解码原则。
3. **重建搜索/宿主能力瓶颈**：NIST 的 CTC01/FTC08/CTC04、F-046 的 CTC03/05、B-030 的非解析面证据、B-007/009/010/012/013 的 kernel 拒绝。读对特征不等于重建匹配，放宽阈值不允许。
4. **必须等上游或产品决策**：mates、SolidCraft 的 linked-subassembly 子件可见性/BOM、PDM 方向、组件级 appearance、Y-up 旋转、SolidCraft 自身 STEP round-trip 丢面。本地改转换器无法解决。

最重要的现实约束：**本机缺少覆盖这些问题的真实样本**。仓库内只有 `plugin/package/sw2sc/tests/` 下 22 个继电器装配/零件夹具和大量合成字节测试；NIST 19 件、GrabCAD 356 件、五个私人尺寸样本、F-047/B-019/B-020/FTC07 等具名文件都不在仓库。因此“机制可行性”和“本机可验证性”必须分开看：多数项即使机制可行，也无法在本机完成 `ROADMAP.md:103-114` 的验收闸门。

建议先做：**重建前缀剪枝 → F-035 up-to-next/face → VarFillet 的 Rust 移植与边引用规则 → B-014 性能缓存 → F-011 把已有 CLI 检查接入 survey**。同时先澄清 **F-046 的 Python/Rust parity 冲突**。这些都有现成代码骨架或合成测试，风险可控。

## 2. 评级口径

- **机制可行性 High**：主路径、双语言入口和诊断手段齐全；剩余是数据分类或增量工作。
- **机制可行性 Medium**：已有部分实现，但规则未完全归纳，或需要重建搜索配合。
- **机制可行性 Low**：缺数据、需上游能力，或需求本身被 owner/上游决策否决。
- **本机可验证性 高**：本仓库有真实或合成样本，可跑回归并看到结果。
- **本机可验证性 中**：只有合成测试，或只有私有夹具可做局部检查。
- **本机可验证性 低**：必需样本不在本机，只能等原作者环境。

## 3. 分项评估

### 3.1 读取与尺寸（Priority 1 与活动行）

| 项目 | 机制可行性 | 本机可验证性 | 依据与硬阻塞 | 建议 |
|---|---|---|---|---|
| B-028 / F-038 尺寸保留 | **High** | 低 | 共享尺寸/关系机制、Python/Rust 实现、诊断工具和详尽合成测试都就位。剩余是约十几个“目标不存在于任何可读记录”、11 个值歧义点距、零值尺寸、3D 草图和库特征尺寸。五个私人样本与 census 基准不在本地。 | 先恢复 owner/分支，再按类别增量推进；不得为歧义值编造约束。 |
| F-032 / F-044 / F-045 圆角/倒角、合并面、全圆角 | Medium | 低 | 边组解析、候选求解、平行面全圆半圆构造、Python/Rust 对称测试均存在。剩余具名件 spring_base、Key Way、NIST FTC07 不在本地；SolidCraft 无 full-round 原语，只能用两个半宽圆角近似，内核接受度属另一个问题。 | 按记录布局逐项归纳；每项先补合成字节测试，真实件回原作者环境验证。 |
| F-006 / F-036 通用 3D 草图 | Medium | 低 | 点读取与 3D 放置路径已通，NIST FTC10 已完全解码。CTC02 仍被 `3DSketch1` 阻塞，文件不在本地；曲面选择还耦合重建搜索。 | 先拿到 CTC02 或脱敏样本，再归纳剩余布局。 |
| F-035 up-to-next / up-to-face 拉伸 | Medium | 中 | `end_type` 解析、`to` extent 写入、type 6/9/5 已有合成回归；剩余是把 up-to-next/face 映射到现有面搜索。CTC03 另有 flip-side cut 宿主缺口。 | 机制风险可控，优先做；宿主缺口单独记录，不把 CTC03 失败算作 reader 失败。 |
| B-019 / B-020 旧编号漂移与镜像圆心 | Medium-Low | 低 | 起始号搜索、高 bit 标签恢复、按位置重映射、替代圆心机制已存在并有合成测试；两个剩余问题都绑定具体旧文件。B-020 真圆心处无点记录。 | 不猜圆心；若再推进，只能用“镜像圆心对实体验证”并接受与搜索耦合。 |
| F-036 / F-047 平面、草图块、缺失弧端点 | **Low** | 低 | `moSketchRegion_c`、`moSketchChain_c` 已解码并明确“线索已用尽”：Bucket 3、PartT_7 18、Rocker Arm 9/11 在文件任何记录中都不存在。草图块没有入口代码。 | 暂不排期；除非有新文件或实体/相切推算方案，否则属于死路。 |
| F-034 曲线阵列的弯曲/无间距路径、split face/surface 引用 | Low-Medium | 低 | 代码刻意把弯曲、无间距、无唯一路径写成 TBD；split 只确认过一种 `moCompProfile_c` 布局，真实件不在本地。 | 暂不排期；先收集能归纳新布局的样本。 |
| F-034 其他镜像/阵列、扫掠、螺纹、combine、曲面、钣金 | Low | 低 | 多数类仍为 TBD 占位；honesty revert 已从解码路径移除从保存实体反推几何的捷径；钣金是独立大工程。 | 作为长尾类目按 blocker 数逐项立项，不与当前优先级混排。 |

### 3.2 搜索、重建与几何证明（Priority 2 / Priority 3）

| 项目 | 机制可行性 | 本机可验证性 | 依据与硬阻塞 | 建议 |
|---|---|---|---|---|
| 通用 no-build 诊断与前缀剪枝 | **Medium** | 中 | 形状签名、`verify.LAST`、最接近结果、eval/face 缓存、惰性组合枚举、重复平面前缀跳过都已就位；剩余是真正的前缀剪枝。私人超时件和零损失基线不在本地。 | **优先做**；任何剪枝必须通过“零个此前匹配件丢失”闸门。 |
| NIST CTC01 +0.6%、FTC08 无匹配/超时、CTC04 无匹配 | Medium-Low | 低 | 诊断签名能把 +0.6% 指到环/切除方向，但共同瓶颈是搜索空间和 300 s 预算；NIST 文件不在本地，不能用更大 timeout 当修复。 | 等前缀剪枝完成后，在原作者环境按 19 件全跑 A/B。 |
| F-046 CTC03/CTC05 Draft/Move Face 重建匹配 | Medium | 低 | 0.18.0 已写入转换，但 Python 仍从保存实体取面、Rust 把 draft/moveface 标回 TBD，parity 结论互相矛盾；CTC03/05 全为 `mismatch / no build to compare`。 | **先统一 Python/Rust parity 声明**，再把它当搜索问题处理；不得放宽 B-027 几何判据。 |
| F-032 VarFillet / FTC07 边引用 | Medium-Low | 低 | 半径从 KeyWords 逐边读取，边引用框架存在；Rust 搜索无 `VarFillet`/`radius_per_edge`，`edge_refs` 对 FTC07 返回 1 边而非 8。FTC07 还被 sketch text 独立阻塞。 | 先补 Rust 移植与合成边分组测试；FTC07 不可承诺 exact。 |
| F-034 独立 Body Move/Copy 复制 | Medium | 低 | 刚体 move 已写并有 Python/Rust 合成测试；独立复制的 copy 标记/新 body 记录未解码。 | 沿现有 move 矩阵框架扩记录；需要公开夹具。 |
| F-034 曲面 draft | Low | 低 | 面来源在 Python 中仍依赖保存实体，Rust 已改 TBD；honesty revert 禁止再用实体反推。 | 暂不排期。 |
| B-030 旋转体只读宿主面证据 | Low | 低 | 双向布尔差原生接受，宿主缺非解析面的 exact 描述符；`verify.rs` 无 exact 即拒绝；明令不得放宽阈值。 | 准备上游复现，不等本地修复。 |
| B-007/009/010/012/013 kernel-bound 几何 | Low | 低 | thread winding、blend-of-blends、self-intersecting torus、trimmed cone、fitted blend 都是 STEP/内核表示层拒绝或丢面；具名件都不在本地且不可公开提交。 | 只做最小公开复现和上游证据，不本地绕过。 |

### 3.3 装配、配置与产品化（Later）

| 项目 | 机制可行性 | 本机可验证性 | 依据与硬阻塞 | 建议 |
|---|---|---|---|---|
| F-005 mates → joints | Low | 低 | `Config-0-MatesList` 未解码，没有 reader 入口；当前 occurrence 全部 grounded。 | 先做格式证据，再谈实现。 |
| F-005 预 2015 MS-OLEPS 属性 | Medium | 低 | Python 有属性集读取路径，Rust `props.rs` 明确未移植且会引入 code-page 依赖；189 个样本无一使用该格式。 | 优先级低，除非有真实预 2015 文件。 |
| F-007/F-013 按配置抑制 occurrence / 装配摆放 | Medium | 中 | 零件配置已由 SolidCraft 配置表切换，私有装配夹具可局部验证；但文件是否逐配置保存 occurrence 抑制/可见标志尚未证实。 | 先做“数据是否存在”的探针，再决定映射；不要硬编码全局 hidden。 |
| F-010/F-022/B-016 虚拟组件、linked 子件可见性/BOM | Low | 低 | virtual component 只保留名字/位置；F-022 明确等 SolidCraft PR 14860；hidden 子实例被 linked STEP 故意省略。 | 等上游，不做 host 无法承载的补偿。 |
| F-009 组件级 appearance | Medium-Low | 低 | 只有 Parasolid body/face 颜色写入；组件级 appearance 无 reader/writer，来源与优先级未解码。 | 先做字段证据，不与 F-014 混同。 |
| F-017 向上游贡献格式发现/修复 | Medium | 外部 | cadmpeg 需 DCO 与 provenance；SolidCraft 代码必须 Rust；clean-room 禁止泄露私有格式证据。 | 只提交脱敏格式事实和最小复现。 |
| F-018 PDM inside SolidCraft | Low | 外部 | issue 2869 方向是无 server/lock，版本 PR 暂停；必须跟随上游决策。 | 不本地另起 PDM 服务器。 |
| F-024 Windows 打包 | Medium | 中 | GUI/vault 和平台测试已存在；仍需 Python，属工程化而非格式问题。 | 可在有 host 环境时单独排期。 |
| F-012 Y-up 旋转 | Low | 不适用 | owner 明确把 SolidCraft 全局 up axis 设为 Y，不希望 importer 写旋转；写了会重复旋转。 | 不做。 |

### 3.4 其他 open ISSUES（未进路线图）

| 项目 | 机制可行性 | 本机可验证性 | 判断 |
|---|---|---|---|
| F-008 同名 STEP 替代几何 | Low | 低 | F-004 已解决主路径；多数样本无成对 STEP，fallback 会掩盖 feature-tree 失败。 |
| F-011 自动打开 SolidCraft 验证 | Medium | 中 | `check_steps.py` 与 GUI 打开逻辑已存在，缺的是接入 survey 和结果判读；不能把“能打开”当几何匹配。 |
| B-001 suppressed 实例无 host 等价物 | Low-Medium | 中 | 可见性已写，语义错误在 host BOM；需上游支持 suppressed≠hidden。 |
| B-002 存储 bbox 偏差 | Medium | 低 | 只影响检查口径，可按陈旧元数据处理；缺公开样本确认哪侧陈旧。 |
| B-003 精确文件名找引用件 | Medium-Low | 中 | 可做大小写/相似名候选，但 GrabCAD 集里文件真的缺失或改名，猜测会引入错误引用。 |
| B-004 Sitrak 缺 bbox | Low | 低 | 数据缺失，不是代码问题。 |
| B-005 linked property 当文本 | Medium | 低 | 可解析公式串，但需先定义 SolidCraft 的公式/链接属性承载和求值语义。 |
| B-014 多 B-spline 支撑 fillet 慢 | Medium | 低 | Rust 有同类实现，可做投影缓存；慢样本不在本地，且不能牺牲 B-008 的 0.016 mm 贴合度。 |
| B-015 SolidCraft re-export 丢面 | Low | 低 | sw2sc 写出的 STEP 是闭合的，丢失发生在 host Insert Design round-trip；需上游复现。 |

## 4. 推荐执行顺序

### 第 0 步：先消除文档/实现矛盾（成本低，收益高）

1. 统一 F-046 的 Python/Rust 表述：Python 仍从保存实体取面、Rust 标 TBD，必须先决定真实状态。
2. 确认 B-028/F-038 的 owner；当前无本地分支，路线图已改为可认领。
3. 不把 reader 已修但重建未中的项（F-035/CTC03/05）当作 reader 失败重复立题。

### 第 1 步：机制现成、可用合成测试推进

1. **重建前缀剪枝**：在现有签名/缓存/惰性枚举上扩展，严格做零损失 A/B。
2. **F-035 up-to-next/face**：复用 `end_type` 与 `to` extent 基础设施；宿主 flip-side cut 单独记录。
3. **VarFillet 的 Rust 移植与边引用规则**：先补合成测试，FTC07 不做 exact 承诺。
4. **B-014 性能缓存**：在不改变贴合度的前提下优化投影。
5. **F-011 接入 survey**：复用已有 CLI/打开工具，明确“可打开”只是诊断。

### 第 2 步：需要原作者环境或新样本

1. B-028/F-038 尺寸保留按类别继续；五个私人样本和基准必须在场。
2. F-032/F-044/F-045 的具名圆角件、F-006/F-036 的 CTC02、B-019/B-020 的旧文件、F-034 的弯曲阵列/新 split 布局，先取样本再归纳规则。
3. F-007/F-013 装配按配置摆放：先探测文件里是否有逐配置 occurrence 标志。

### 第 3 步：上游/产品决策，不作为本地实现排期

B-030、B-007/009/010/012/013、F-010/F-022/B-016、F-012、F-018、B-015、mates。准备最小复现和格式事实，等待 SolidCraft/cadmpeg 上游能力或 owner 决策。

## 5. 共用验收闸门

任何本地改动仍需满足 `ROADMAP.md:103-114`：先写失败回归；Python/Rust 同步；`python -m unittest discover -s tests` 与 `cargo test --release -p sw2sc-core` 通过；release examples 的 `compare_features.py`/`compare_designs.py` 零新增差异；重建基线零损失；19 个 NIST 全部实跑后发布精确计数；工作日志/CHANGELOG/ISSUES/路线图同步；`python tools/publish.py check` 通过。当前缺样本时，只能完成合成回归层改动，不能声称几何或尺寸验收完成。

## 6. 一句话建议

**先做前缀剪枝与 F-035/VarFillet 这类“机制已就位”的小批次，同时把 F-046 的 parity 矛盾讲清；其余大多数要么是数据不足，要么是宿主/上游问题，不宜用猜读取或放宽阈值来换表面进度。**
