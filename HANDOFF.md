# sw2sc-asm 交接文档

日期：2026-12-16  
分支：`feature/asm-import`  
最近提交：`9d36d12`（已推送到 `origin/feature/asm-import`）  
工作区：已跟踪源码已提交；`plugin/sw2sc.zip` 不入库。

---

## 0. 2026-12-16 续 6：`挂钩` 圆角边映射与构造线；`测试座底座` 重建超时定位

### 续 6.1 `挂钩.SLDPRT`（4 个特征）圆角重建失败

- 现象：插件端导入后回退为内嵌实体，报告 "the tree's rebuild didn't match the solid"；
  Python 转换却显示 6 特征匹配。真实保存实体与重建产物体积/面积只差
  `5845.373 / 2958.673` vs `5844.524 / 2956.784`（在 0.1% 容差内），
  所以 Python/CLI 的布尔差校验接受了错误设计，宿主逐面校验 `check_shape_by_faces`
  发现面不匹配（`face check: no matching rebuilt face`）而拒绝。
- 根因：SolidWorks 圆角边引用里的面号是草图内部实体号，需映射到我们的曲线 id `l1..l9`。
  `fillets.solve` 只靠邻接关系反推，而这个 9 边封闭轮廓邻接高度对称，产生 36 个候选边集；
  正确解排在第 25 组（索引 24），但 `MAX_SOLUTIONS=40` 枚举截断在前 20 组、
  `MAX_FILLET_CHOICES=10` 只试前 10 个。排第 4 的错误候选把 `圆角1` 的两条水平边放到
  `l3`（3 mm 边）上，实际 SolidWorks 在 `l9`（5 mm 边）上。
- 修复：按用户选定方案 C 从记录解码映射：
  - 拉伸特征的 `moFromSktEntSurfIdRep_c` 按轮廓链顺序列出侧面表面号；结合草图曲线
    handle id 排序（升序循环移位，最大 cid 即闭合边排第一）并校验列表是 1..N 且构成闭环，
    得到 `v -> curve id`。`挂钩` 解码为 `{2:l8, 3:l1, 1:l2, 9:l3, 8:l4, 7:l5, 5:l6, 6:l7, 4:l9}`，
    与保存实体 kind 72 圆角面标签逐一吻合。
  - 新增 `Feature.side_curves`（Python `sketchread._side_curves` / Rust
    `features::read::side_curves`），`fillets.candidates` 的 `fixed` 映射直接绑定侧面，
    不再猜测。`圆角1/2` 候选从 36/15 降为各 1 个，边集与保存实体一致；Python 体积/面积
    `5844.52409092777 / 2956.7836153794833`，`same_shape_by_faces` True。
  - 插件真实宿主端到端通过：2.27 s 采用特征树。

### 续 6.2 `挂钩` 草图2 的辅助线被识别成实线

- 用户指出截图中的 `草图2` 里几条线是辅助线。核查：SolidWorks 段记录中这些线的
  `flag=0`（构造线），唯一的普通曲线是圆 `c1`（`flag=1`，段记录 `a==c` 为同一 rim 点）。
  原 `_read_segments` 要求至少 2 条普通线/弧能匹配已读边，而完整圆点对没进 `pairs`，
  导致整个段记录被丢弃，`l1/l2` 被写成实线穿过 `c1` 轮廓，SolidCraft 报
  “由 c1 围成的轮廓现在被另一条曲线切断”。
- 修复：Python `sketchread._read_segments` 与 Rust `features::sketch::read_segments`
  把完整圆弧点加入匹配集合，校验条件改为 `normal` 非空且
  `good >= min(2, len(normal)) && 2*good >= len(normal)`；仍保留防误读编号的约束。
  新增 `tests/test_segments.py::CircleWithConstructionLines`。修复后 `草图2` 只有 `c1`
  非构造，SolidCraft 时间线无警告，体积/面积不变，插件端到端 2.5 s 通过。

### 续 6.3 `测试座底座.SLDPRT`（26 特征）重建超时（用户问是否沉台孔问题）

- 结论：**不是沉台孔数据问题**；`M2 六角凹头螺钉的柱形沉头孔` 等孔特征已正常读出。
  报错 `Tries: 0 / Timed out: true / no build to compare` 是搜索在到达完整设计前
  300 s 预算耗尽。
- 根因 1：`阵列(线性)1`/`阵列(线性)4` 的 `count2 = 1`（第二方向未使用），旧逻辑
  `count2 != 0` 就枚举垂直方向，每个阵列多出约 40 组无效组合；每组都触发完整评估，
  时间全耗在 阵列1 → 阵列4 → 镜向3 阶段。已修 Python `verify.py` 与 Rust `search.rs`：
  `count2 <= 1` 不生成 dir2；顺带修复 Rust 阵列 `dir1` 用 `as i64` 截断斜向小数的问题。
- 根因 2：`圆角1` 实际 32 条边（8 个小方孔 × 4 竖边），后 7 个孔由 阵列/镜向复制。
  旧解析有两处错：
  1. 切除特征（`moICE_c`）的侧面表号列表在 `moFromSktEnt3IntSurfIdRep_c`，之前只解析凸台用的
     `moFromSktEntSurfIdRep_c`；新增 `_surface_ids_3int`（首条条目紧跟类名两字节垫片、
     后续步长 28 字节），`切除-拉伸1` 表面号 `[2,4,3,1]` 正确映射到 `l4,l3,l1,l2`。
  2. 圆角边选择里的 pattern/mirror 修饰引用（`moMirPatternSurfIdRep_c` /
     `moLPatternSurfIdRep_c`，其 stamp 后的字段是下一个 class tag 而非面号）被旧
     `_edge_refs` 当普通面引用，32 条边四元组分组错位；现在过滤 `v >= 0x8000` 的修饰引用。
     另外 SolidCraft 复制面名带 `@F<feature>.<instance>` 后缀，`fillets` 解析时先剥离后缀，
     再按基础面匹配。
- 验证：手工构造正确方向/阵列/镜向前缀验证，`圆角1` 候选能给出 32 条边（之前 0）；
  `挂钩` 端到端回归通过；Rust `cargo test --release -p sw2sc-core --lib` 117 项通过；
  Python `test_segments`/`test_fillets`/`test_fully_decoded` 通过；插件已重编并 `plugin check` 通过。
- 仍未完成：`测试座底座` 在当前搜索下仍会在 300 s 内超时，卡在 `阵列`/`镜向` 的
  **种子特征集合**枚举（目前是按前置特征后缀集合 × 方向暴力试）。下一步需要从记录解码
  阵列/镜向的种子特征列表，或优化搜索顺序/剪枝，才能让这类 26 特征零件自动重建成功。

### 续 6.4 一并提交的既有改动

- `9d36d12` 同时包含此前工作区未提交的改动：`HostEvaluator`/`CliEvaluator` 的
  已暂存设计 edges 缓存（`verify::design_key`）、`NO_SOLID_CLASSES` 增加 `suObArray`
  （尺寸数组只有显示/参数记录，不产生实体）。

本轮改动文件：

```text
sw2sc/features.py
sw2sc/sketchread.py
sw2sc/fillets.py
sw2sc/verify.py
plugin/sw2sc-core/src/features/mod.rs
plugin/sw2sc-core/src/features/read.rs
plugin/sw2sc-core/src/features/sketch.rs
plugin/sw2sc-core/src/fillets.rs
plugin/sw2sc-core/src/search.rs
plugin/sw2sc-core/src/verify.rs
plugin/sw2sc-core/src/cli.rs
plugin/sw2sc-plugin/src/lib.rs
tests/test_features.py
tests/test_segments.py
HANDOFF.md
```

---

## 0.1 2026-12-15 续 3：孔向导（Hole Wizard）本地化尺寸、漂移的类 tag 与空消息（上模板.SLDPRT）

## 0. 2026-12-15 续 3：孔向导（Hole Wizard）本地化尺寸、漂移的类 tag 与空消息（上模板.SLDPRT）

- 用户报 `D:\戚书峰\TRN9\工装\动触片折弯\上模板.SLDPRT` 无法正常转换：1 个拉伸（50×50×15）+
  4 个 M5 沉台孔（2×2 线性阵列，间距 35）+ 1 个 M6 螺纹孔（板中心，钻头 Ø5、深 15）+
  孔螺蚊线标注。之前 `打孔尺寸(%根据)内六角圆柱头螺钉的类型1` tbd "hole's size not read"、
  `M6 螺纹孔1` tbd "moCompEdge_c not converted yet" → 特征树重建不匹配，退回内嵌实体。
- 根因 1：SolidWorks 简体中文的孔向导参数名没在 `_HOLE_PARAMS`/`hole_param` 里。该文件实测：
  `通孔孔直径` 5.5、`通孔孔深度` 15、`柱形沉头孔直径` 10、`柱形沉头孔深度` 5.7（M5 沉台孔）；
  `通孔螺纹孔钻头直径` 5.0、`通孔螺纹孔钻头深度` 15（M6 螺纹孔）。Python（features.py）与
  Rust（features/mod.rs `hole_param`）都补了这些名字及同族常见名（锥形沉头孔直径/角度、
  孔直径/深度、钻头角度、螺纹孔钻头直径/深度）。
- 根因 2：一个文件里第二次出现的 Hole Wizard 特征记录类 tag 会漂移到别的类（`_class_tags`
  用 record 序号推 tag，嵌套对象计数器与 SolidWorks 不一致）：上模板/上模垫板的 `M6 螺纹孔1`
  被读成 `moCompEdge_c`，上模固定板 `M4 螺纹孔1` 成 `moDisplayRadialDim_c`，模柄成
  `moFromEndSpec_c`。记录本身仍在 named 里，`_recover`/`recover` 的 KeyWords 纠正原来只覆盖
  Extrusion/Cut，现补上：KeyWords 里 `<HoleWizard Name="…">` 同名的已有记录强制改回
  `moHoleWzd_c`（Python sketchread.py `_recover` + Rust features/read.rs `recover`）。
- 根因 3（插件宿主）：特征树重建成功后，插件返回的 loss report 里被吸收的草图（孔轮廓
  草图3/草图5）`why` 为空 → report item 的 message 为 ""，宿主拒绝整份导入
  （"at most 4096 items, each a printable message of at most 1024 characters …"）。Rust
  `convert.rs` 的 kept 项在 why 为空时改用默认说明 `absorbed: the sketch makes no solid of its own`。
- 结果：上模板现在 7 个特征重建并与保存实体一致：
  `草图1 / 凸台-拉伸1 / 草图2 / 打孔尺寸…（counterbore Ø5.5 深15，沉台 Ø10×5.7）/ 阵列(线性)1
  （seed [7]，dir1 x 2×35，dir2 z 2×35）/ 草图4 / M6 螺纹孔1（Ø5 深15，中心）`；体积/面积
  `34530.959322908646 / 9365.336167250127`、19 面与导入实体一致，`same_shape_by_faces` True；
  Python 与 Rust 输出的特征一致（草图1 的构造线数量仍有既有的 Rust/Python 小差异，与孔无关）。
  插件 `plugin test`（真实宿主，重编 wasm）：该件通过（7.8 s）；`plugin check` 0 error/1 warning；
  夹具 6 例仍 5 过（`assembly_embedded` 为 HEAD 上既有的失败）。
- 同目录其它带孔零件修复后的读取情况（只 `features.read` 验证，未逐一端到端）：
  上模垫板（暗销孔 Ø5.5 深5 + 2×2 阵列 + M6 Ø5 深15）、下模镶件（M5 Ø4.2 深30）、
  底板（M5 柱形沉头孔 Ø5.5/Ø10×5.4）、模柄（M6 柱形沉头孔 Ø6.6/Ø11×9 已读出；
  `M4 螺纹孔1` 仍 "hole's size not read"——其参数名未匹配；`moDerivedCosmeticThread_c`
  标注仍是 tbd，可后续处理）。
- 验证：Python 新增 `HoleWizardTests`（3 项）；Rust read.rs 新增 2 项（中文孔参数、漂移 tag
  归位）；Python 全量 233 项仅剩既有失败 `test_same_named_part_configuration_gets_a_suppress_column`；
  `cargo test --release -p sw2sc-core --lib` 112 项通过。
- 续 4（草图1 中心线被写成实线）：上模板是旧版本升级到 2015+ 流的文件，`草图1` 的 segment
  记录仍用旧版“点记录位置”编号（0..6），而流已是新版起始号；原实现按文件年龄只试一种编号，
  新版流用 `id-1` 解不到位置 5/6，两条中心线没有被标成 construction，被当成实线切断 50×50
  轮廓（SolidCraft 警告“由 l1, l2, l4, l3 围成的轮廓现在被另一条曲线切断”）。Python
  `_read_segments` 与 Rust `read_segments` 现在每个草图都同时尝试两种编号、取匹配到已读边更
  多的一种（平手按文件年龄）；上模板 `草图1` 的 l5/l6 现为 construction，插件产物同步重建
  7 个特征并通过 `plugin test`（7.2 s）。Python 与 Rust 各加一条升级流用例（续 3 记录中
  “Rust/Python 构造线数量差异”即根因于此）。
- 续 5（`模柄.SLDPRT` 重建失败）：该件保存实体只是一个 Ø20×30 圆柱 + M6 沉台通孔 + 两端 1 mm
  倒角；`凸台-拉伸2`（Ø40×10）、`M4 螺纹孔1`（3D草图3 点 (0,0,-15) 在体外）与 `阵列(圆周)1`
  对保存实体都没有作用。根因有多层：
  1. 第二个孔的 3D 定位草图 `3D草图3` 记录类 tag 漂成 `moHoleWzd_c`，`_recover`/`recover` 只
     纠正 Extrusion/HoleWizard，没有把 KeyWords 里的 `<Sketch Type="3D草图">` 纠正回
     `mo3DProfileFeature_c`；于是 `M4 螺纹孔1` 的尺寸读不到（"hole's size not read"），
     `3D草图3` 反被当成孔。现已按 KeyWords 的 Sketch（含 3D 类型）纠正漂移的草图类。
  2. `孔螺蚊线2/3/4` 的 `moDerivedCosmeticThread_c` 不在 absorbed 注解表里，保持 tbd；已补。
  3. 重建搜索：`reachable` 的 `first_scale` 哨兵写反（无 scale 特征时 `i < len(order)` 恒真，
     体积剪枝全部失效），导致错误方向分支（如 `凸台-拉伸2` 当切除挖掉 2800 mm³）耗尽 300 s
     预算；已改为仅在存在 scale 且位于其前时才跳过。另允许“对实体无作用”的拉伸/孔走不变分支
     （模柄的 `凸台-拉伸2`、`M4 螺纹孔1` 与只阵列它们的圆周阵列），并按离参考体积远近排序候选。
  4. `倒角2` 的边引用有 4 条：2 条在外圆柱两端（feature 80），另 2 条引用不产生任何面的
     `凸台-拉伸2`（feature 105）侧面；`fillets.candidates` 因此返回空（用户怀疑的“倒角问题”
     实际是引用里含不存在的面，不是倒角参数）。现在会丢掉引用特征在已建实体中没有任何面的边，
     用剩余 2 条边求解，正好匹配保存实体的两个圆锥面。
  结果：`模柄.SLDPRT` 现在 10 个特征重建并与保存实体一致（体积 7790.291、面积 3115.078、
  8 面，`same_shape` True）；Python 转换 10.8 s，`plugin test` 3.1 s 通过并采用特征树。SolidCraft
  截图里的 “5 seam edges added to faces that wind around their surface” 只是回退到导入实体时对
  STEP 曲面接缝的修复提示，与倒角无关；重建成功后不再走该回退。

本轮改动文件：

```text
sw2sc/features.py
sw2sc/sketchread.py
sw2sc/verify.py
sw2sc/fillets.py
plugin/sw2sc-core/src/features/mod.rs
plugin/sw2sc-core/src/features/read.rs
plugin/sw2sc-core/src/convert.rs
plugin/sw2sc-core/src/search.rs
plugin/sw2sc-core/src/fillets.rs
tests/test_features.py
tests/test_segments.py
```

---

## 0.1 2026-12-15 续 2：草图偏移（OFFSETEDGE）写成 SolidCraft 原生偏移

- 用户指出 `衔铁.SLDPRT` 的拉伸切除草图（`草图3`）在 SLDPRT 里是用 **Offset Entities（偏移）**
  画的，要求设计里也用 SolidCraft 草图的偏移，而不是两个无约束的圆。查文件：`草图3` 两圆
  r=0.475 是 `草图2` 两圆 r=0.5 向内偏移 0.025 mm 的结果——草图流里有两条
  `OFFSETEDGE`（type 16）关系把偏移圆和源弧配对，每个偏移圆后面有一份
  `moArcBackedUpData_c`（源弧的 rim 点×2、圆心、`sgEntHandle` 源句柄 + 偏移距离 2.5e-5），
  以及 `sgOffsetDim` 类的两个尺寸 D1/D2 = 0.025 mm（KeyWords 显示 0.03）。
  之前 `sgOffsetDim` 不在 `_DIM_CLASSES` 里（只有 `sgSkOffsetDim`），备份的源弧也没人读，
  所以 `sk.dims`/关系都为空，草图输出就是没约束的两个圆，另加两条由 type 16 句柄与
  `srec_geom` id 巧合撞上而物化出来的无意义构造弧。
- 读（Python `sketchread.py` + Rust `features/sketch.rs`）：
  - `_link_edge_offsets` / `link_edge_offsets`：只认 type 16 + 备份源弧。扫描
    `moArcBackedUpData_c` 块用该记录自带头（三个 `-12345` + 版本 13000；类名只在第一个
    记录内联出现，后续实例只有 tag 0x8318，不能靠名字找）→ 取 rim 点（写两次）与圆心、
    随后的 `sgEntHandle` 句柄与距离；每个 type 16 关系里能在 `curve_of` 解析成圆的是输出圆，
    另一个句柄查备份表得源圆；要求源圆与输出圆同心、半径差等于距离（1e-7 容差）才收，
    记入 `sk.edge_offsets`。仅在此非空时，再读该草图 `sgOffsetDim` 类名后 400 字节内的
    D… 参数为 `('D1','sgOffsetDim',0.025,[])` 尺寸（**不把 sgOffsetDim 加进 `_DIM_CLASSES`**：
    在 `4102EA NO静簧` 这类混用偏移尺寸与普通尺寸的草图里会重排类边界，把本来读对的
    D2 角度 / D4 竖直距离覆盖掉——已避开）。
  - `relation_constraints` 里 type 16 不再把其句柄当曲线 record 去物化构造线/弧（它们只是
    entity handle 编号撞上 `srec_geom` id；`4102E骨架` 草图5、`NO静簧` 草图19、`轭铁` 草图7
    因此少了几条无意义的构造曲线，约束/点不变）。
  - `_proj_sources` / `proj_sources`（`design.py` / `design.rs`）：在 `design()` 生成草图前，
    把每个偏移源圆（圆心、半径，模型空间 mm，经当前草图平面/`flip_frame` 变换）匹配到此前
    已生成草图里的圆曲线，得到投影来源 `(sketch 特征 id, curve id)`；`草图3` 的源是 `草图2`
    的 c2（上圆 (0,5.9)）与 c1（下圆 (0,3)）。
- 写（`design.py` `_edge_offset_plan` + `_offset_sketch_feature`，Rust `design.rs`
  `edge_offset_plan` + `offset_sketch_feature`）：当草图只由这些偏移圆组成、数量与 `sgOffsetDim`
  尺寸一致且每个源都解析到时，直接输出 SolidCraft 原生偏移结构（不经过 CLI）：
  - 源圆写成带 `project` link 的构造圆（`links[].source = {type:"sketch_curve", sketch:<源草图>, curve:<c?>}`，
    点 `fixed:true` + `link`），即 SolidWorks 外部引用的对应物；
  - 输出圆保持 `c1`/`c2`（`profile_loops` 不变），`offsets` 记 `{closed, distance, outputs, sources:[[源圆,true]]}`
    `distance = 源半径-输出半径`（内偏为正）、`constraints` 记
    `{type:"offset_distance", output, param:"草图3_D1", reverse:false, value:0.025}`，
    `reverse = 输出半径 > 源半径`（外偏），参数 `草图3_D1/2` 进 `sk.params`；
  - `_renumbered_features` / `renumbered_features` 同步重编号 `links[].source.sketch`。
- 验证：
  - `衔铁` Python 与 Rust(`convert_one`, CliEvaluator) 转换均采用特征树（6 features）；
    两者 `草图3` 结构一致（仅浮点末位差）。SolidCraft CLI `sketch.inspect`：`dof 0`、
    `fully_constrained true`、links/offsets/offset_distance 均被识别；`eval` 体积/面积
    `29.077261056745 / 119.47245109330895`，无 timeline 错误；改 `草图3_D1=0.03` 体积变化，
    改 `草图2_D3=1.2`（源圆直径）时源投影与偏移一起跟随变化。
  - `plugin test`（临时目录 + 真实宿主）：衔铁 case 通过（1.69 s）；`plugin check` 0 error /
    1 warning（memory 1024 MiB）。现有夹具 6 例中 5 过，`assembly_embedded` 失败
    （`invalid type: null, expected a map`）——它在 HEAD（18f1230）上同样失败，本轮未动汇编路径。
  - Python：新增 `EdgeOffsetTests`（6 个合成用例）+ 真实件用例 + 重编号用例；
    全量套件 229 项，除 HEAD 上本来就失败的
    `test_same_named_part_configuration_gets_a_suppress_column`（装配配置列，与本轮无关）外全过。
    Rust `cargo test --release -p sw2sc-core --lib`：110 项通过（新增 3 个偏移用例）。
  - 回归对照（HEAD worktree vs 当前，对桌面 8 个零件逐草图比较）：
    `4102EA NO静簧`/`外壳`/`线圈`/`铁芯` 输出完全一致；`4102E骨架` 草图5、`NO静簧` 草图19、
    `轭铁` 草图7 仅少上面的无意义构造曲线（约束/点一致）。
- 未做/后续：`轭铁.SLDPRT` 草图7 是同款偏移圆（r0.475←r0.5，D1/D2=0.025，type 16 在
  句柄 2/3、5/6 上），但源弧不是备份块而是草图里的构造圆（(2.5,-3.5) r0.5 有记录且无
  0x81ec 句柄），本轮 `edge_offsets` 为空、保持原样（该件是钣金件，特征树本就不会重建）；
  以后可从草图内构造圆/几何反推源圆来支持。另：插件 Rust 版 `草图2` 的尺寸比 Python 少
  `草图2_D2`（distance 5.9），是本轮之前就有的差异，未处理。

---

## 0.2 2026-12-15 续 1：G9KC 与衔铁圆记录

- 实际在用的 G9KC 文件是 `C:\Users\Miao\Desktop\G9KC测试座.SLDPRT`（旧文档写的是另一台机器的
  `C:\Users\qishu\...`）。这个文件的特征树只有 3 个凸台、4 个倒角，没有旧文档提到的
  `凸台-拉伸4` / `倒角5`；SolidCraft 参考体积/面积为
  `46124.357893 / 14783.343519`，旧文档的 `46048.7458 / 14816.1357` 和旧保存状态数字不属于这个版本。
  后续继续用这份文件时，以实际读到的特征树和参考值为准。
- 面级校验失败的根因不是面几何：手写完整设计（含 splitflip）的 351 个面与参考逐一匹配，但 SolidCraft
  的 pattern 会把倒角/圆角副本面标成 `exact: false`，宿主面级校验因而不接受。新增
  `sw2sc.verify.expand_pattern_blends` 与 Rust `pattern::expand_pattern_blends`：从 pattern seed
  移除 chamfer/fillet，按各 pattern 实例平移找到副本边，再把显式 blend 特征追加到设计末尾。
  展开后的 G9KC 设计 351 面全部 `exact: true`，Python 的布尔校验和
  `same_shape_by_faces` 均通过。另修复 `_renumbered_features` / `renumbered_features` 对
  `@F<id>.<n>` 形式 pattern 引用未重编号的问题。
- 修复 `_prefix_state` / `prefix_state`：原状态不含当前特征草图的平面（和圆弧中心选择），
  一个平面候选失败后，`dead` 状态会把同一特征的其他平面候选一起跳过。这正是只有一个拉伸的
  `线圈.SLDPRT` 报告 `Tries: 0, Timed out: false, no build to compare` 的原因。修复后
  Python 转换出完整 `草图1 + 凸台-拉伸1`，插件端到端约 2.6 s 并正式采用特征树。
- `衔铁.SLDPRT`（只有拉伸和切除）失败的原因：`草图3` 的两个圆被点句柄读成了错误圆心/半径
  （数据来自点句柄的歧义中心），`_read_sketch` 没有用草图自己的 full-circle 记录纠正。
  按“不从保存实体取几何”的约定新增 `sw2sc.sketchread._circles_from_records` 与 Rust
  `features::sketch::circles_from_records`：只在唯一一条草图记录圆经过该圆被读出的点时纠正。
  同时修复 Python `_tol_tiers` 把最后的 0.05 mm 容差写成 `5e-2`（坐标单位是米，等于 50 mm）
  的错误，并把拉伸的 start-offset 回退放在所有方向的普通拉伸之后，避免相同体积/面积但位置
  错误的候选先被检查。现在 `衔铁` 的 Python 转换输出完整的 6 个特征，插件端到端约 1.5 s
  并正式采用特征树。`轭铁.SLDPRT` 的 `草图7` 也出现同款错误圆读数，记录圆读到的是
  `(8, 0.000475)` / `(17, 0.000475)`，值得后续回归该零件。
- 验证：Python 定向测试 115 项通过（skipped 15）；Rust `cargo test --release -p sw2sc-core --lib`
  107 项通过；
  `solidcraft-cli plugin check plugin/sw2sc.zip` 0 error / 1 warning（memory 1024 MiB）。
  G9KC 插件端到端在本轮搜索顺序调整前约 292 s 仍输出只有 1 个 import；`外壳.SLDPRT`
  在本轮后续修复前 Python rebuild 约 356 s 超时（搜索大量耗在 `凸台-拉伸5` 的候选上），
  两者在最终改动后尚未重新端到端验证。
  下一步仍是优化搜索顺序/缓存，让复杂零件在预算内走到已经通过面级校验的展开设计。

本轮改动文件：

```text
sw2sc/verify.py
sw2sc/sketchread.py
sw2sc/solidcraft.py
sw2sc/design.py
plugin/sw2sc-core/src/pattern.rs
plugin/sw2sc-core/src/search.rs
plugin/sw2sc-core/src/convert.rs
plugin/sw2sc-core/src/features/sketch.rs
plugin/sw2sc-core/src/lib.rs
tests/test_kernel.py
tests/test_verify_shape.py
tests/test_converter.py
tests/test_features.py
```

---

## 1. 交接摘要

这个仓库做两件事：

1. **Python 转换器**：把 SolidWorks `.sldprt/.sldasm` 转成 SolidCraft `.solidcraft` 设计 JSON。
2. **Rust WASM 插件**：在 SolidCraft 里直接打开 `.sldprt/.sldasm`，输出设计 + 导入报告；
   特征树只有在**整棵树重建成功且通过宿主的校验**时才会被采用，否则退回内嵌实体。

本轮继续处理 **G9KC测试座**（桌面：`C:\Users\qishu\Desktop\G9KC测试座.SLDPRT`）。
最重要结论：

- 上一版交接里“`凸台-拉伸2` 必须 `new_body`、两个实体交叠导致 `切除-拉伸1` 差 205 mm³、
  切除草图需要翻转帧”的结论是**调试时用错了草图1的平面**造成的。
  搜索里正确的选择是：`草图1` 平面 1、`凸台-拉伸1` 方向 `negative`、`凸台-拉伸2` 用
  `join`；`切除-拉伸1`/`切除-拉伸2` 平面 0、方向 `negative`，都不需要 `flipframe`。
  这样文件保存的状态 26–30（体积/面积）可以精确对上。
- 已用本机 cadkit-kernel 的保存状态工具确认：G9KC 的每个特征都有保存的实体状态，可作逐特征校验。
- 本轮实现了：**凹边倒角的填充重建**（Python + Rust）、**共面合并后的按面对边回退**
  （Python + Rust）、**线性阵列 seed 的后缀搜索**（Python + Rust）、
  **非对称倒角的分边 flip 分组**（Python + Rust）。
- 手写完整设计（带分边 flip、正确阵列方向）最终体积/面积与文件完全一致：
  `46048.7458378707 / 14816.1356874775`（文件 `46048.7458378717 / 14816.1356874783`），
  `verify.same` 和 `verify.same_shape`（布尔差）为 True；
  **但 `verify.same_shape_by_faces` 仍为 False**，而插件宿主用面级校验，
  所以 G9KC 插件侧目前仍会退回“只导入实体”，还没有完全修好。

---

## 2. 本轮改动与验证

### 2.1 几何纠正（G9KC）

搜索正确选择（Python 验证，逐状态匹配保存状态）：

| 特征 | 平面 / 方向 / 操作 |
|---|---|
| 草图1 | 平面 1 |
| 凸台-拉伸1 | `negative` / `new_body` |
| 圆角1 | 候选 0，`flip=False` |
| 草图3 | 平面 0 |
| 凸台-拉伸2（记录类是切除类，`alt_kind=boss`） | `positive` / `join`（不是 `new_body`） |
| 草图4 | 平面 0 |
| 切除-拉伸1 | `negative` / `cut`，无需 `flipframe` |
| 切除-拉伸2 | `negative` / `cut` |
| 凸台-拉伸3 | 平面 0 / `positive` / `join` |
| 切除-拉伸3 | 平面 0 / `negative` |
| 切除-拉伸4 | 平面 0 / `negative`（through all） |
| 凸台-拉伸4 | 平面 0 / `positive` / `join` |

保存状态对上的体积/面积（26–30）：`28160/7408`、`28100.984/7350.058`、
`51641.670/9324.305`、`51077.730/9732.505`、`51042.690/9859.745`。

### 2.2 凹边倒角：填充重建（Python + Rust）

`倒角1` 是凹边倒角，会在 SolidWorks 中**增加材料**（保存状态 31 体积从 51042.690 升到
51142.907）。SolidCraft 的 `solid.chamfer` 只会切除，直接写 native chamfer 会被拒绝。

- Python：`sw2sc/fillets.py::chamfer_fills` 从候选边、两侧平面和距离/角度算出三角棱柱，
  写入 `fillchamfer:<name>`；`sw2sc/design.py` 把它写成 sketch + “join” extrude。
- Rust：`plugin/sw2sc-core/src/fillets.rs::chamfer_fills`、
  `design.rs::fillchamfer`、`search.rs` 的 chamfer 分支同样尝试。
- G9KC `倒角1`：候选 4、`flip=True` 的填充结果体积/面积
  `51142.907 / 9801.631`，与保存状态 31 一致；填充特征的名称仍是 `倒角1`，
  使后续阵列可以按名字引用它。

### 2.3 共面合并后的按面对边回退（Python + Rust）

SolidCraft 会把 SolidWorks 中分离但共面的面合并到更早的特征名下，例如 G9KC `倒角2`
引用的 `side,169,14/16` 在重建体中不存在同名面。`fillets.candidates` 在名字求解
没有结果时，回退为：在仍存在的端面上，与任意 side 面组合找边。

- G9KC `倒角2` 由此得到 12 个候选；候选 0、`flip=False` 与保存状态 33
  `51153.636 / 9825.096` 一致。
- Rust 侧已同步同样的回退。

### 2.4 线性阵列 seed 后缀搜索（Python + Rust）

以前只猜“最后一个实体特征 / 最后一个凸台之后 / 从最后一个凸台起”三组。现在改为
遍历阵列前所有特征的**后缀**作为 seed 集合；cut 类起点优先，且同一类里短后缀优先。

G9KC 结果：

- `阵列(线性)1`：seed = `('切除-拉伸1','切除-拉伸2','倒角1','凸台-拉伸3','倒角2','倒角3')`，
  `dir1=(-1,0,0)`，`dir2=(0,0,1)`，输入/计数/间距来自文件；
  体积/面积 `47731.851 / 13340.992`。
- `阵列(线性)2`：seed = `('切除-拉伸3','切除-拉伸4','凸台-拉伸4','倒角5','倒角4')`，
  **方向应是 `dir1=(0,0,1)`，间距 7.1**（不是 x 方向；x 方向虽然体积/面积相同，但阵列位置错）。
- `阵列(线性)3`：seed 在前一组基础上再加 `阵列(线性)2`，
  方向 `dir1=(0,0,1)`，间距 21.7。

> 注意：阵列方向只在体积/面积上匹配是不够的，必须检查保存状态的面的坐标；
> x 方向与 z 方向的副本位置不同，但本文件里总体积/面积可能相同。

### 2.5 非对称倒角的分边 flip（Python）

SolidCraft 的单边倒角按每条边的**面法线**选参考面，同一个倒角特征里不同朝向的边
会得到不同的距离/角度分配。例如 `倒角4`（用户确认：**0.60 mm × 30°，反转方向勾选**）
的 8 条边有两类方向，单用一个 `flip` 会让其中 2 条短边的两个距离对调。

- Python 新增 `sw2sc/fillets.py::chamfer_variants`：按 side 面法线的 model-Z 符号分组，
  枚举每组的 flip（优先顺序：`pos=False`，`neg=True`，`zero=True`）。
- `sw2sc/verify.py` 在非对称倒角时生成 `splitflip:<name>`，`sw2sc/design.py` 按组写出
  多个 chamfer 特征（`倒角4`、`倒角4 (2)`、`倒角4 (3)`），并在阵列的 `features`
  里把带 ` (n)` 后缀的同名拆分特征一起带上。
- `倒角3`（1 mm × 30°）也要分组：`pos=False`、`neg=True`，与保存状态 34
  `51152.943 / 9826.391` 一致。
- `倒角2`（1.5 mm × 12°）只有 zero 组，正确 flip 为 False；
  `倒角5`（0.45 mm × 75°）同样只有 zero 组，正确 flip 为 True。
- Rust 侧已同步：`fillets.rs::chamfer_variants`、`design.rs` 的 `splitflip` 分支和
  pattern 拆分特征名展开、`search.rs` 的分组 flip 搜索。
  `cargo test --release -p sw2sc-core --lib` 102 项通过，`build.ps1` 已重编
  `plugin/sw2sc.zip`。

### 2.6 验证

已实跑：

```text
python -m unittest tests.test_features tests.test_fillets tests.test_verify_shape
Ran 91 tests in 12.103s
OK (skipped=11)

cd plugin
cargo test --release -p sw2sc-core --lib
test result: ok. 102 passed; 0 failed
```

本轮同步后还实跑了：

```text
cd plugin
pwsh -NoProfile -File build.ps1   # Rust wasm + plugin/package/sw2sc/sw2sc.wasm + sw2sc.zip
& 'D:\Program Files\SolidCraft\solidcraft-cli.exe' plugin check sw2sc.zip
# 0 error(s), 1 warning(s)（memory_mib 1024 > 128，预期）
```

插件端到端（临时目录，不提交私有样本）：

```text
plugin test <临时目录> --json
# g9kc: passed, 139986 ms
# 输出设计: features = 1（只有 id=3 的 import），仍退回内嵌实体，没有采用特征树
```

完整 Python 套件本轮未重跑；插件端 G9KC 目前仍然会因为面级校验不通过而退回实体。

---

## 3. 当前卡点

- **面级校验未通过**：手写完整设计（含 `splitflip` 和正确阵列方向）的体积/面积与参考完全一致，
  `verify.same_shape`（布尔差）通过，但 `verify.same_shape_by_faces` 为 False。
  最后一次面级 diff 在加入 `splitflip` 之前看到：`阵列(线性)1` 副本里 cut2 侧面/倒角3 等
  面几何不一致；加入 `splitflip` 后还没有重新跑这张 diff。
- Rust 侧已经同步 `chamfer_variants`/`splitflip` 与 pattern 拆分特征名展开，并已重编
  `plugin/sw2sc.zip`；但面级问题没解决前，插件侧仍不会采用特征树。
- 搜索仍很慢：G9KC 的倒角候选（34 个 × 多个 flip 组合）和阵列后缀会让搜索树变大；
  重建后的插件端到端一次约 **140 s**（`plugin test` 的 g9kc case），
  插件 `TIME_BUDGET=300 s` 内能否走到完整正确设计还没确认。
- 插件端 G9KC 目前仍以 “its solid, with the feature tree in the metadata
  (the tree's rebuild didn't match the solid)” 导入（属降级结果，不是崩溃）；
  重建后 `plugin test` 输出的设计只有 1 个 import feature。

---

## 4. 常用命令（PWSH7）

```powershell
cd 'E:\CT\sw2sc'
python -m unittest tests.test_features
python -m unittest tests.test_features tests.test_fillets tests.test_verify_shape

$env:PATH = "$env:USERPROFILE\.cargo\bin;" + $env:PATH
cd 'E:\CT\sw2sc\plugin'
cargo test --release -p sw2sc-core --lib
pwsh -NoProfile -File build.ps1
& 'D:\Program Files\SolidCraft\solidcraft-cli.exe' plugin check sw2sc.zip
```

插件端到端（临时目录，不要把私有样本提交进仓库）：

```powershell
# 把 plugin/sw2sc.zip 解到临时目录，加上 G9KC测试座.SLDPRT 和 tests/g9kc.json
& 'D:\Program Files\SolidCraft\solidcraft-cli.exe' plugin test <临时目录> --json --out <输出目录>
```

本机 cadkit-kernel 状态工具（只在本机，不在 sw2sc 仓库）：

```powershell
# 文件每个特征的保存实体状态：面数、体积、各特征自己的面
E:\CT\cadkit-kernel\target\fast\examples\state_read.exe 'C:\Users\qishu\Desktop\G9KC测试座.SLDPRT'
E:\CT\cadkit-kernel\target\fast\examples\state_faces.exe 'C:\Users\qishu\Desktop\G9KC测试座.SLDPRT' '倒角4'
# 本次为对比面加了本地临时 example：
# E:\CT\cadkit-kernel\crates\ck-swedit\examples\state_diff.rs
# 用法：cargo build --profile fast -p ck-swedit --example state_diff，再传入两个特征名
```

架构与关键文件（与上一版相同）：

| 文件 | 作用 |
|---|---|
| `sw2sc/features.py` | 特征/草图/配置读取；`_edge_lines` 的端面 tag 现也认 81（仅保留） |
| `sw2sc/design.py` | 设计 JSON；本轮加 `fillchamfer`、`splitflip`、阵列拆分特征名展开 |
| `sw2sc/fillets.py` | 候选边匹配；本轮加 `chamfer_fills`、`chamfer_variants`、merges 回退 |
| `sw2sc/verify.py` | 候选搜索；本轮加凹边填充、倒角分组 flip、阵列后缀 seed |
| `plugin/sw2sc-core/src/fillets.rs` | Rust 侧 edge/face 读取、candidates、`chamfer_fills`、`chamfer_variants` |
| `plugin/sw2sc-core/src/design.rs` | Rust 侧设计写入；`fillchamfer`、`splitflip`、阵列拆分特征名展开 |
| `plugin/sw2sc-core/src/search.rs` | Rust 侧搜索；凹边倒角填充尝试、分组 flip、阵列后缀 seed |
| `plugin/sw2sc-core/src/features/read.rs` | 特征读取；`_edge_lines` 端面 kind 81 |

---

## 5. 建议的下一步

1. 先对加入 `splitflip` 后的完整设计重新做面级 diff，找出 `same_shape_by_faces` 仍失败的面；
   重点看特征拆分后的阵列副本（`倒角3`/`倒角4` 被拆成多个 chamfer，阵列 seed 是否把
   每个拆分特征都复制了、副本面是否与保存状态一致）。
2. Rust 侧已经同步并重编插件；面级问题修好后，重新跑临时目录的 G9KC `plugin test`，
   检查最终设计是否从 1 个 import feature 变为特征树。
3. 如果搜索太慢，再优化候选剪枝/顺序；目前优先保证几何和面级校验正确。
4. Python 与 Rust 的 splitflip 已同步；后续仍按“先改 Python 再镜像 Rust”的约定走，
   并在提交前跑 Python 定向测试与 `cargo test --release -p sw2sc-core --lib`。

---

## 6. 本轮提交

上一提交 `b255ca3` 包含：

```text
sw2sc/design.py
sw2sc/features.py
sw2sc/fillets.py
sw2sc/verify.py
plugin/sw2sc-core/src/design.rs
plugin/sw2sc-core/src/features/read.rs
plugin/sw2sc-core/src/fillets.rs
plugin/sw2sc-core/src/search.rs
HANDOFF.md
```

本次同步提交（Rust 侧 splitflip + 文档更新）包含：

```text
plugin/sw2sc-core/src/design.rs
plugin/sw2sc-core/src/fillets.rs
plugin/sw2sc-core/src/search.rs
HANDOFF.md
```

提交信息建议：`Sync one-sided chamfer flip groups into the plugin`
