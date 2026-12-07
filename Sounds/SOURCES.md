# 音频素材来源与排除声明

本目录收录「星际茶餐厅 / Interstellar Cha Chaan Teng」武器开火音效的运行时单声道 WAV 切片，由免费分享站点转载的原始音频经去削波、切片、防刺耳 EQ 与响度归一化处理得到。

**版权与许可排除声明**：以下两组音频素材**明确排除**在本仓库的 MIT（代码）与 CC BY 4.0（原创资产）授权范围之外（详见根目录 `LICENSE-ASSETS.md`）。原采集页面本身亦为转载并标明「仅供学习与参考」、无明确开源或 CC 许可；本模组为非营利、无打赏渠道的社区模组，此处仅保留原始来源信息以供溯源，本作者不对这两组音频主张版权，亦不向第三方提供再授权。若原权利人要求下架，将立即移除或替换。

## 素材来源

| 运行时目录与文件 | 用途 | 采集来源页面 | 备注 |
|---|---|---|---|
| `AyameICCT/RedCannon105mm/mbt_01.wav`<br>`AyameICCT/RedCannon105mm/mbt_02.wav` | 105毫米「红炮」开火音效（`AyameICCT_RedCannon105mm_Shot`，2 条完整切片随机） | https://sc.chinaz.com/yinxiao/190716158150.htm | 站长素材转载免费音频，原站标明仅供学习与参考；明确排除在 MIT 与 CC BY 4.0 之外。 |
| `AyameICCT/CSLR4/scout_01.wav`<br>`AyameICCT/CSLR4/scout_02.wav`<br>`AyameICCT/CSLR4/scout_03.wav` | CS/LR4 狙击步枪开火音效（`AyameICCT_CSLR4_ScoutShot`，3 条完整切片随机） | https://sc.chinaz.com/yinxiao/190609222440.htm | 站长素材转载免费音频，原站标明仅供学习与参考；明确排除在 MIT 与 CC BY 4.0 之外。 |

## 处理说明

- 所有文件统一为 RimWorld 1.7 3D 地图声源标准格式：**44.1 kHz、单声道、16-bit PCM WAV**。
- 处理步骤：修复源音频削波采样、切除尾音截断残段、3 ms 头部淡入（起音对齐 2.6–8.9 ms）、60/80 ms 尾部平滑淡出、2.5–6.5 kHz 刺耳频段克制衰减、-18 LUFS 响度统一、-2.0 dBTP 真峰值软限幅。
