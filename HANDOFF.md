# sw2sc-asm 交接文档

日期：2026-12-14（提交于 2026-12-15 凌晨）  
分支：`feature/asm-import`  
基线：`b255ca3`（本轮同步与本文档在同一个提交中，提交号见 `git log`）  
工作区：已跟踪源码已提交；`plugin/sw2sc.zip` 不入库。

---

## 0. 2026-12-15 继续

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
