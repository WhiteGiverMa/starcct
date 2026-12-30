# 星际茶餐厅

当前状态：制作中

计划制作内容：（GPT味地说，「在此处写了的不代表代码的最终状态」）

一个与玩家“亦敌亦友”的隐藏派系，以及许多给玩家的QOL优化内容。这些优化内容后续可能可以单独做成模块化的mod。

使用边缘世界的神奇力量生产食品级塑料：只需要化合燃料、中性胺和精炼技术。比起从茶餐厅处购买，制作本身是亏本的，但塑料的存在本身就比使用更珍贵的材料更值得。

把来路不明的各种食品包进塑料包装里卖出去。当你把食品重新包装时，无论它曾经用什么制成，都将焕然一新——你的殖民者利用你的力量从超凡的量子层面重构了它们。这当然是对食品安全负责的，甚至殖民者们自己吃也不会有什么问题。

另外，「食品级塑料」在超凡智能手中也可以当作工程塑料、特种塑料使用。

从茶餐厅处购买他们扩充自己的散装军团的关键道具——「重构密钥」。它可以改变机械族尸体的派系，从而使你的机械师可以复活他们打败的机械族敌人。

这种密钥生产复制的技术是被机械超凡智能封锁的，每次使用它，都会被记上一笔。

或许它给你带来的麻烦，正是你以战养战的机会。

# "The Slop Line"

> 以下内容都是AI写的，没有经过我的精修。在此分割线以上的部分AI被禁止内容编辑、只能忠实翻译。

---

Mod name: **无人智胜：次世代外贸武备与战术网** / **Unmanned Dominance: Next-Gen Export Armory** (`whitegiver.ud`，游戏内按当前语言单语显示)

适用于 RimWorld 1.7（Waylith），创意工坊简介与发布清单见 [`Docs/Workshop/`](Docs/Workshop/)。

- 收录21世纪及次世代外贸轻重武备（CS/LR4、CS/LR49、凌星战斗步枪、玻利瓦尔冲锋枪、维克托、机械族反器材步枪、105 毫米「红炮」等）。
- 启用 Biotech 后提供「无人智胜」作战单位（模块化机器犬、宇宙员、扬子龟、船长）与战术频带网络、战术司令总台及新能源充电桩。
- 附带星际茶餐厅标准的食品级聚丙烯塑料颗粒与片材生产、加工食品封装为包装生存食品、塑料互转、工程塑料零部件与玻璃钢合成。
- 提供星际茶餐厅通讯台批发订购、全息加盟招牌与重构密钥机械体尸体收编服务。

## 依赖与 DLC

- **Harmony**：必需。
- **Biotech**：重构密钥与有毒垃圾共熔需要。
- **普通玻璃钢合成**：无需 DLC。

## 功能文档索引（`Wiki/`）

- [Wiki 总目录](Wiki/README.md)：全部文档与开发资料入口。
- [通讯台订购与全息招牌](Wiki/Comms-Shop.md)：通讯台商店、空投付款、招牌双路径点单与崩溃艺术家心情。
- [重构密钥](Wiki/Reprogramming-Key.md)：尸体归属转换、搬运分批、堆叠上限、贴图与重命名修复。
- [食品包装](Wiki/Food-Packaging.md)：包装规则、包材记录、实验设置、C 口粮、肠粉条与猪肠粉。
- [玻璃钢合成](Wiki/Plasteel-Synthesis.md)：合成配方、有毒垃圾共熔、Craftable Plasteel 与旧档兼容。
- [武器](Wiki/Weapons.md)：CS/LR4、CS/LR49、凌星战斗步枪、玻利瓦尔冲锋枪、短剑 PDW、机械战争反器材家族与 105 毫米「红炮」。
- [本地化与构建](Wiki/Localization-And-Build.md)：中英本地化、构建命令与贴图／招牌／QA 工具入口。
- [验证与升级边界](Wiki/Changelog-And-Verification.md)：按时间顺序保留全部历史验证、哈希、浅测与升级复核记录。

## 构建与开发入口

```sh
dotnet build Source/AyameICCT/AyameICCT.csproj -c Release
```

- 程序集目标：`net10.0`。
- 可通过 MSBuild 属性覆盖：`GameRoot`、`HarmonyPath`。
- 输出：`Assemblies/AyameICCT.dll`。
- 游戏安装目录仅用作引用，构建不会自动部署。
- 不要把 Harmony DLL 复制进本模组。
- 贴图、招牌与离线 QA 入口见 [本地化与构建](Wiki/Localization-And-Build.md) 和 [Tools/](Tools/)。

## 许可与知识产权声明

本模组为非营利、不开设任何打赏或收费渠道的 RimWorld 社区模组，采用代码与原创资产分层许可：

- **代码与工程定义**：[MIT License](LICENSE)（涵盖 `Source/`、`Assemblies/`、`Defs/`、`Patches/`、`Tools/`）。
- **原创美术、文案与文档**：[CC BY 4.0](LICENSE-ASSETS.md)（涵盖 `Textures/`、`Languages/`、`README.md`、`Wiki/`、`Docs/` 中的原创内容）。
- **明确排除项**：以下两组第三方武器开火音频明确排除在 MIT 与 CC BY 4.0 之外：
  - `Sounds/AyameICCT/RedCannon105mm/`
  - `Sounds/AyameICCT/CSLR4/`
  - 素材取自免费分享站转载，原站标明仅供学习与参考。
  - 来源链接与声明见 [LICENSE-ASSETS.md](LICENSE-ASSETS.md) 与 [Sounds/SOURCES.md](Sounds/SOURCES.md)。
