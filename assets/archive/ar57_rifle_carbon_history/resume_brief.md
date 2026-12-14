你的图片读取功能恢复了。请重新调用 `inspect_image` 读取参考图，并接着完成这把 Neta AR57 一体托步枪的程序化矢量绘制与视觉自检交付。

## 请重新读取的参考图
- `G:\dev\starcct\Textures\Things\Item\Equipment\WeaponRanged\LingxingBR.png`
- `G:\dev\starcct\Textures\Things\Item\Equipment\WeaponRanged\CSLR4.png`
- DMS 写实军事风参考：`C:\Users\A1337\AppData\Local\Temp\opencode\dms_weapons\NorthRedFlag_art.png`（以及同目录的 `2A46_art.png`、`RH120_art.png`）

## 额外风格与结构强调（重点别踩坑）
1. **DMS 写实军事风**：整体保持冷峻、扎实的军工硬派矢量质感（对齐 DMS 与 `starcct`），不要画成偏卡通或动画风。
2. **AR 味下机匣抛壳弹匣井**：机匣下方保留清晰可辨的 **AR-15 风格下机匣空弹匣井轮廓**（作为向下抛壳通道，带 AR 弹匣井的直斜外框与收口结构，里面空置抛壳，不插下弹匣）。
3. **真实 P90 上置横排弹匣**：上置半透明长弹匣里的 5.7×28mm 子弹必须符合真实机械结构——**垂直于枪身水平横躺排列**（严格 90° 侧视图下透过烟熏半透明匣壁看到密排的黄铜弹底/圆截面或双列交错圆点与末端转膛结构，绝不要画成弹尖朝天竖着立一排）。
4. **一体式无手枪握把老枪托**：彻底去掉手枪后握把，采用流畅传统步枪一体式枪托与托颈，严格 90° 正交侧视、枪口朝右、比例修长协调。

## 交付位置（勿改 `G:\dev\starcct`）
全部写入 `C:\Users\A1337\AppData\Local\Temp\opencode\ar57_rifle_carbon\`：
- `final/` 下 3 套配色变体（经典原木胡桃木一体托 / 军绿橄榄合成托 / 边缘世界工业深灰黑铁配），均为 `512×512` RGBA 透明背景 PNG；
- `showcase.png`（三套配色总览 + 128px/64px 缩略图预览 + 简洁比例标注）；
- `details.png`（上置半透明横排弹匣、AR 式空弹匣井下抛壳槽、一体托颈与扳机区放大特写）；
- 可复现 `.py` 绘制脚本与简短 `REPORT.md`。

生成完毕后请务必再次调用 `inspect_image` 亲自目视验收成品图，确认轮廓、比例、透明通道、横排弹匣与 AR 弹匣井细节无穿帮后再一次性交卷。尾段仍按 `C:\Users\A1337\.agents\skills\subagent-capability-gap\SKILL.md` 汇报。
