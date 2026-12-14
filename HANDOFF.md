# sw2sc-asm 交接文档

日期：2026-12-14  
分支：`feature/asm-import`  
最新提交：`79b95ed Try the other turn of a cut's sketch frame`  
工作区：干净；`plugin/sw2sc.zip` 已按当前源码重编（zip 不入库）。

---

## 1. 交接摘要

这个仓库做两件事：

1. **Python 转换器**：把 SolidWorks `.sldprt/.sldasm` 转成 SolidCraft `.solidcraft` 设计 JSON。
2. **Rust WASM 插件**：在 SolidCraft 里直接打开 `.sldprt/.sldasm`，输出设计 + 导入报告；插件本身仍以 STEP 内嵌实体为主，不写原生特征树。

本轮（两个提交）做完的事：

- **草图文字**：解析 `sgTextHandle` / `moDimText_c` / `utCharFormat_c`，写成 SolidCraft 原生文字 link；SolidCraft 用同一字体自己画字。
- **线性阵列方向**：从 `moLineRef_w` / `moEdgeRef_c` 解出方向边，取引用特征草图直线的方向，搜索时先于世界轴尝试。
- **中文特征名**：`凸台` / `切除` 计入 `alt_kind`；凸台被读成切除时同时试 `join` 和 `new_body`。
- **切除草图帧翻转**：`flipframe:<草图>` 候选，处理面平面 x/y 方向符号读反的情况。

测试状态（本轮实际跑过的）：

- `python -m unittest tests.test_features`：**73 项通过，6 skipped**。
- `cargo test -p sw2sc-core --lib`：**102 项通过**。
- `solidcraft-cli plugin check sw2sc.zip`：**0 error / 1 warning**（1024 MiB 内存，预期）。
- 完整 Python 套件本轮**未重跑**。

---

## 2. 本轮改动与验证

### 2.1 草图文字（Python + Rust）

改动文件：

| 侧 | 文件 | 内容 |
|---|---|---|
| Python | `sw2sc/features.py` | `SketchText` dataclass、`Sketch.text` |
| Python | `sw2sc/sketchread.py` | `_read_text` / `_named_string` / `_string_at` / `_doubles_at`，替换原来“text 不转换”的 problem |
| Python | `sw2sc/design.py` | `text_link`，写 sketch 的 `links` |
| Rust | `plugin/sw2sc-core/src/features/mod.rs` | `SketchText`、`Sketch.text` |
| Rust | `plugin/sw2sc-core/src/features/sketch.rs` | `read_text` 及其 helper |
| Rust | `plugin/sw2sc-core/src/design.rs` | `text_link` |

SW 记录布局（实测 推片二 草图19）：

- `moDimText_c`：`FF FE FF <len>` + UTF-16，值 `<r180>1B</r>` → 文本 `1B`、角度 180°。
- 其后紧跟两个 double：文字锚点 `(4.9198, 6.4448) mm`。
- `utCharFormat_c`：同样字符串格式，值 `仿宋`；其后紧跟一个 double：**cap height = 0.5 mm**。
- `sgTextHandle` 后面还有 244 个缓存轮廓点（仅显示缓存，未使用）。

写出的 link（SolidCraft 自己保存的格式，已实测）：

```json
{"id":"j1","kind":"text","source":{"type":"text","text":"1B","font":"仿宋",
 "height":0.5,"at":[4.9198,6.4448],"angle":3.14159265359,"style":{"align":"center"}}}
```

要点：

- `angle` 是**弧度**，不是度。
- `height` 是 cap height（mm）；`font` 可给字体名或 `.ttf` 路径。
- 旋转文字加 `style.align = "center"`（SW 的 `<r180>` 文字包围盒大致以锚点居中）。
- 只写 link、不写字形曲线时，SolidCraft 求值会按字体重生成（已实测：剥掉曲线后文字拉伸体积不变）。
- **但**：如果引用该草图的拉伸把 `profiles` 钉死到具体曲线 id，剥掉曲线会报 `unknown complete source profile`。文字草图必须走 `profiles: all`（本仓库对无曲线草图就是这样）。
- 真实实体上的切除实测：带 link 会切、去掉 link 不切；**特征必须写在零件所在 component 里**，否则切除看不到实体（0 效果）。

### 2.2 非世界轴线性阵列（Python + Rust）

- `sw2sc/features.py`：`PatternFeature.pattern_dirs`；`sketch_line_directions`；`_pattern_directions`（用 `_edge_refs` 读 `moLineRef_w` / `moEdgeRef_c` 引用的边，取边两侧面所属特征草图的所有直线方向，双向、去重）。
- `sw2sc/verify.py`：线性阵列的 `axes` 先用 `pattern_dirs`，再退回 6 个世界轴；`path`（曲线驱动阵列）仍然优先。
- Rust：`features/mod.rs::sketch_line_directions`、`features/read.rs::pattern_directions`、`search.rs` 同样的候选顺序。

G9KC测试座实测：

```text
阵列(线性)1 dirs [[1, 0, 0], [0, 0, -1]]
阵列(线性)2 dirs [[1, 0, 0], [0, 0, -1]]
阵列(线性)3 dirs [[1, 0, 0], [0, 0, -1]]
```

**未做**：阵列的 seed 特征。记录里的 `moExtObject_c` 有一组面引用（G9KC 指向 `凸台-拉伸1` 的 1/4/2/1/3 面），目前没有用它，`what` 仍用“最后一个实体特征 / 最后一个凸台之后 / 从最后一个凸台起”三种启发式。

### 2.3 中文默认名与 new_body

- `sw2sc/features.py` 与 Rust `read.rs`：`Boss|Бобышка|凸台`、`Cut|Вырез|Enl|切除` 设置 `alt_kind`。
- `verify.py` / `search.rs`：`alt_kind == "boss"` 时操作试 `join` 和 `new_body`。

G9KC `凸台-拉伸2`（记录类是切除类、名字是凸台、SolidWorks 里“合并结果”未勾选）：

| 操作 | 体积 |
|---|---|
| 默认（cut） | 21968.24 |
| join | 45465.13 |
| **new_body** | **51597.87** |

两实体 `28100.98 + 23540.69 = 51641.67`，与文件状态 28 完全一致。

### 2.4 切除草图帧翻转

- `sw2sc/features.py`：`Sketch.flip_frame`。
- `sw2sc/design.py`：翻转时 `x_dir`、`y_dir` 同时取反（保持右手系），并把所有点 u 取反（镜像回原位）；等价于“面平面的 y 方向读反”。
- `sw2sc/verify.py`：首个之后的 cut 增加 `flipframe:<草图>` 候选。
- Rust：`Sketch.flip_frame`、`design.rs` 同样处理、`search.rs` 的 `frames` 维度。

注意：**只翻 `y_dir`（左手系）实测不行**——SolidCraft 只切了 1 mm；必须“转半圈 + u 镜像”的右手系写法。

---

## 3. 当前卡点（G9KC测试座）

按 `凸台-拉伸2 = new_body`、`切除-拉伸1` 翻转帧：

| 状态 | 体积 |
|---|---|
| 文件状态 28（凸台-拉伸2 后） | 51641.67 |
| 切除-拉伸1 后（我们） | 50872.59 |
| 切除-拉伸1 后（文件状态 29） | 51077.73 |

- 切除轮廓面积实测 **43.38 mm²**，43.38 × 13 = **563.94**，与文件该步切除量一致。
- 翻转后实际切除 **569.08**（多了 5.14），总体积差 **205 mm³（0.4%）**，仍大于 `REL = 1e-3`。
- 剩余偏差不在轮廓，而在**两个实体的重叠/摆放**：基体 `z 0…11`，凸台 `y 11…21, z -19…19`，两者在 `y 11…20, z 0…11` 交叠。
- **倒角1 仍是 0 候选**：它引用 `('end',117,1) + ('side',117,6)/(side,117,4)`（117 = 切除-拉伸1），但重建体里没有 `F7:*` 面（切除没切到基体并生成面，或面被并入已有面），所以现有的面/边求解无解。引用本身已正确读出。

整树重建搜索很慢：`verify` 对每个候选起一次 `solidcraft-cli`，G9KC 用 120 s 预算没跑出匹配；Rust `TIME_BUDGET = 300 s`，Python 可用 `SW2SC_TIME_BUDGET` 调。

---

## 4. 常用命令（PWSH7）

```powershell
cd 'e:\CT\sw2sc'
python -m unittest tests.test_features

$env:PATH = "$env:USERPROFILE\.cargo\bin;" + $env:PATH
cd 'e:\CT\sw2sc\plugin'
cargo test -p sw2sc-core --lib
pwsh -NoProfile -File build.ps1
& 'D:\Program Files\SolidCraft\solidcraft-cli.exe' plugin check sw2sc.zip
```

注意：

- `cargo` 不在默认 PATH，要加 `%USERPROFILE%\.cargo\bin`。
- SolidCraft CLI 在本机 `D:\Program Files\SolidCraft\`；插件示例 `CliEvaluator::find()` 只找 `C:\Program Files\...`，跑示例要先设 `SOLIDCRAFT_CLI`。
- Python 转换：`$env:SW2SC_TIME_BUDGET='120'` 控制重建搜索预算。
- 推送（本机代理）：

```powershell
git -c http.sslVerify=false -c http.proxy=http://127.0.0.1:26561 push
```

---

## 5. 建议的下一步

1. **G9KC 两实体几何**：先对齐 `切除-拉伸1` 的 0.4% 差，看是凸台-拉伸2 的位置/高度，还是基体与凸台的交叠解释不对。
2. **倒角1**：等 `F7:*` 面在重建体里出现后重跑 `fillets.candidates`；若仍 0，考虑用 refs 的**平面**做几何匹配（面名对不上时按平面找边），但不要恢复“从答案反推”的 solid-evidence 路径（代码注释明确禁用）。
3. **阵列 seed**：解 `moExtObject_c` 的面引用，替换 `whats` 启发式。
4. **整树搜索性能**：G9KC/推片二都要几分钟以上；先做候选剪枝或缓存，再谈“重建通过”。
5. Python 与 Rust 的改动本轮已同步；后续先改 Python 再镜像 Rust。

---

## 6. 本轮提交

```text
79b95ed Try the other turn of a cut's sketch frame
0379655 Read sketch text and slanted linear patterns, and Chinese boss names
```

工作区干净，已推送 `feature/asm-import`。
