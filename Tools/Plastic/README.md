# 食品级塑料贴图

## 一条命令重生成

在仓库根目录运行下列命令，生成颗粒和薄片各四档、每档 Astra 和 Neon 各一张，共 **16 张** PNG。

```powershell
py -3.15 -B Tools/Plastic/generate_granule_bags.py
```

首次配置可安装已验证的依赖。字节级复现所用环境为 Windows x64、Python 3.15.2、zlib 1.3.1.zlib-ng。

```powershell
py -3.15 -m pip install Pillow==13.0.0 numpy==2.5.5 scipy==1.18.1 opencv-python==5.1.0.95
```

[统一入口](generate_granule_bags.py) 保留了原脚本名称。[Astra](generate_plastic_astra.py) 和 [Neon](generate_plastic_neon.py) 两个绘图模块各自使用固定种子，在 2048×2048 画布上绘制并缩到 256×256，保留各自的 PNG 编码参数。重生成无需外部图片、字体或历史脚本。

默认写入 `Textures/Things/Item/Resource/<物品名>/`。文件名格式为 `<物品名>_<档位>_<版本>.png`，如 `PlasticGranule_b_astra.png` 和 `PlasticGranule_b_neon.png`。每个目录只放对应物品的八张图。旧版无版本后缀的 PNG 已移除。

## 分档与选图

[两项 ThingDef](../../Defs/ThingDefs/AyameICCT_Items_Plastic.xml) 使用 [AyameICCT.Graphic_StackCountRandom](../../Source/AyameICCT/Graphic_StackCountRandom.cs)。当前上限分别为 500 和 320，表中区间包含两端。

| 档位 | 颗粒数量 | 颗粒外观 | 薄片数量 | 薄片外观 |
| ---- | -------- | -------- | -------- | -------- |
| `_a` | 1 | 一只密封小袋 | 1 | 散膜 |
| `_b` | 2–249 | 三只小袋 | 2–159 | 叠放膜片 |
| `_c` | 250–499 | 三只大袋 | 160–319 | 半卷膜 |
| `_d` | 500 | 装满颗粒的周转箱 | 320 | 大卷膜 |

按 RimWorld 1.7.5028 的 `Graphic_StackCount` 四档算法，单件取索引 0，满堆取 3，其余取 `Min(1 + RoundToInt((float)count / stackLimit + 1E-05f), 2)`。上限变化时仍用原版公式。

- 初始化时沿用 `Graphic_Collection` 的加载流程，用完整路径精确匹配每一对图。每档固定按 Astra、Neon 排列，基类的 `subGraphics` 仅保留四个默认代表。两版都注册到图集。
- 地图上先确定档位，再用 `thingIDNumber` 的乘法哈希高位在该档选一张。相同 ID 在读档和数量变化后保持同一版本。选图不调用随机数生成器，也不额外绘制。
- 原版 `SubGraphicForStackCount` 按数量返回该档默认图。`MatSingle` 和 `MatSingleFor(null)` 取满堆默认图，无实体的 `DrawWorker` 取单件默认图。缺一张时只用同档剩余图，整档缺失会报错并使用游戏的缺图占位。

## 校验和预览

每次运行都在两个独立的 Python 进程中各生成一套完整 PNG。写入前逐张比较 SHA256 和完整字节，解码 PNG 后检查以下条件，失败时以非零状态退出。

- 每张为 256×256 RGBA，外轮廓不贴画布边缘，存在半透明像素和完全不透明的像素。
- 透明像素 RGB 全零，半透明像素为纯黑，即 `trans_rgb_nonzero = 0` 和 `semi_nonblack = 0`。
- 在 `alpha > 0` 和 `alpha >= 128` 两种阈值下，四邻域连通分量均为 1。
- 对颗粒、薄片与 Astra、Neon 的四种组合分别检查。按 alpha 加权的覆盖率和上述两种阈值下的像素数都须满足 `a < b < c < d`。

标准输出为 JSON，含每张图的 SHA256 和像素指标。`--check` 只比较现有贴图，`--output-dir` 把 16 张图平铺到指定文件夹。可在运行目录之外生成深浅背景、64 像素缩略图和边缘放大预览。另传 `--before-dir` 可加入旧版八张平铺的无版本后缀 PNG 作对照。

```powershell
$qa = Join-Path $env:TEMP 'starcct-plastic-qa'
New-Item -ItemType Directory -Force -Path $qa | Out-Null
py -3.15 -B Tools/Plastic/generate_granule_bags.py --check > "$qa/metrics.json"
py -3.15 -B Tools/Plastic/generate_granule_bags.py --output-dir "$qa/png" --preview "$qa/preview.png"
```

## 历史材料

`history/plastic-mod/` 从原 `~/rimmaid/plastic-mod/` 保留全部 26 个源文件、设计稿和资产（不含 Python 缓存）。公开版本仅将文档和脚本说明中的本机私有路径、私人称呼替换为通用写法；其余内容、资产和生成逻辑保持原样。包含原始方案以及 `pk-gpt`、`pk-glm` 两种艺术变体，各自的六张资产和预览均保留。`history/STATUS-plastic-excerpt.md` 仅摘录原工作区状态中相关的塑料历史；没有搬入整份工作区状态或其他模组资料。

**整个 `history/` 都是历史快照，不是当前数值规格或发布流程。** `draft.md`、`DESIGN-recipes.md` 的单位、质量、价格、配方及其“最终/固定”措辞只代表当时讨论。当前游戏实现以仓库 `Defs/`、`Source/` 为准。历史文档里的旧驱动器、游戏和 Temp 路径仅是当时证据位置，不是当前生成器依赖。

历史脚本用途：

| 脚本                                         | 历史用途                                    |
| -------------------------------------------- | ------------------------------------------- |
| `history/plastic-mod/gen_textures.py`        | 初版三档、六文件生成器；旧基础绘图方法      |
| `history/plastic-mod/pk-gpt/gen_textures.py` | GPT 艺术变体；旧 `_c` 箱装后来成为发布 `_d` |
| `history/plastic-mod/pk-glm/gen_textures.py` | GLM 艺术变体，完整保留供对照                |

**请勿将历史脚本的输出目录指向运行贴图。** 旧根生成器只识别旧六文件名单，会删除名单外的 PNG，包括现在的两套图。

### 上一版单套贴图的构图记录

下表保留无版本后缀时期的设计来源。尺寸和具体函数名只适用于旧版。

| 贴图               | 内容                                 | 旧版设计来源                                          |
| ------------------ | ------------------------------------ | ----------------------------------------------------- |
| `PlasticGranule_a` | 一只零碎五金包装大小的密封小袋       | 原 `pouch()`                                          |
| `PlasticGranule_b` | 三只与 `_a` 同尺寸的小袋，松散交叠   | 原 `pouch()`                                          |
| `PlasticGranule_c` | 三只线性 **1.6 倍**大袋，错位叠放    | 原 `pouch()`                                          |
| `PlasticGranule_d` | 敞口食品级周转箱，装满颗粒，卷边箱口 | `history/.../pk-gpt` 的 `granules_c()`                |
| `PlasticSheet_a`   | 三张交叠散膜，一角翻起               | `pk-gpt` 的 `sheets_a()`                              |
| `PlasticSheet_b`   | 约十层膜片叠成一摞                   | `pk-gpt` 的 `sheets_b()`，保持此前缩到 75% 后的外形框 |
| `PlasticSheet_c`   | 用掉一半的斜放膜卷，露出前缘         | 原 Temp 中 `small_roll(extension=10)`，旋转 27°       |
| `PlasticSheet_d`   | 大号横放膜卷，同心卷层与膜舌         | `pk-gpt` 的 `sheets_c()`                              |
