# R2 POC：cadkit `sldprtHistory` → SolidCraft 原生特征

日期：2026-12-14  
样本：`D:/CT/cadkit-kernel/crates/ck-sldprt/tests/fixtures/sw2022_cube_hole_5mm.sldprt`  
目标：证明 `.sldprt` 的 cadkit 特征历史可以直接写成 SolidCraft 原生特征，不经过 STEP。

## 结果

**POC 通过。**

- cadkit `sldprtHistory` 结果：`prefix=0`、`exact=true`、`close=true`、`features=5`。
- 5 个特征：sketch / extrude / plane / sketch / extrude(cut)。
- 适配器：`tools/ckpart_to_solidcraft.py`。
- SolidCraft 求值：`1 body`，体积 `803.650459150638 mm³`，0 个时间线错误。
- 同一零件的 import STEP 路径体积：`803.650459150638 mm³`，完全一致。

也就是说，这条链路已经跑通：

```text
.sldprt
  -> ck-sldprt::import_sldprt
  -> ck-swedit::rebuild_history
  -> ck-part JSON
  -> tools/ckpart_to_solidcraft.py
  -> .solidcraft (native sketch/extrude/plane features)
  -> solidcraft-cli eval
```

## 适配器做了什么

当前只覆盖 POC 需要的子集：

- `sketch`：点、线、圆、construction 标记，`vertical/horizontal/equal/coincident` 约束。
- `extrude`：`add`/`cut`、`blind`/`through`，轮廓环从草图线/圆自动连成。
- `plane`：标准 front/top/right，offset 构造平面。
- 特征 id/名称重编号，生成 SolidCraft 的 `sketch`/`extrude`/`construction_plane` 特征。
- 切除方向：POC 的切除草图在顶面，SolidCraft 的 through cut 需要 `direction:"negative"`；这一点已修正。

## 发现的关键点

1. **两边特征模型确实很接近**，POC 的 5 个特征几乎一一对应。
2. **草图约束引用需要重映射**：ck-part 用 `refs: ["e3"]`，SolidCraft 用 `l: 2` / `a/b` / `p/q` 索引。
3. **轮廓环必须显式给出**：SolidCraft 的 extrude 不会自动从草图所有曲线推断闭合环；POC 需要按端点连通性生成 loops。
4. **切除方向不能直接沿用正方向**：cadkit 的 through cut 从草图平面进入材料；SolidCraft 需要根据草图所在面选择方向。
5. **构造平面仍写成绝对 custom plane**：POC 没有把 sketch 参数化绑定到 construction_plane；后续要改成真正的 feature 引用，才能编辑平面偏移后联动草图。

## 下一步

### 必做

1. 把适配器从 POC 扩到：
   - 圆/圆弧/样条；
   - 更多约束（相切、同心、距离、角度）；
   - fillet/chamfer 的面/边引用；
   - hole/shell/draft/pattern/mirror。
2. 处理 `importBody` 余量：
   - cadkit fallback 的 sldprt blob 不能直接进 SolidCraft；
   - 需要把余量转成 STEP import 特征，或只保留可编辑前缀并明确提示。
3. 用 10-20 个真实零件跑：
   - `complete` 比例；
   - `prefix` 比例；
   - SolidCraft 重建体积/面积/bbox 与原始实体对比；
   - 不允许“重建出错误实体”。
4. 把适配器迁到 Rust（若目标是纯 Rust 转换器）：
   - 可直接调用 `ck-sldprt`/`ck-swedit`；
   - 但建议先以独立 Rust CLI/服务验证，再考虑链进插件。

### 不要现在承诺

- 所有 SLDPRT 完整可编辑；
- 无 STEP 的 fallback；
- 回写 `.sldprt`；
- 插件内直接嵌 cadkit kernel。

## 结论

R2 的核心假设已经验证：**cadkit 的特征历史可以驱动 SolidCraft 原生特征，且 POC 几何与 import STEP 完全一致。**  
下一步不是继续讨论可行性，而是扩大特征覆盖和真实语料验证；在这之前，不应把“完全可编辑”作为产品承诺。
