# 叙事层（v1.0）：给小说规划用的情绪支撑

叙事层把引擎接到小说规划上，只作用在规划层（卷纲单元、章纲、场景卡），不读、不写正文。三块能力：

1. 读者情绪曲线：一串"拍"（一章或一场）→ 读者逐拍的兑现感、意外、压力、牵引，单元峰终，提示。
2. 人物情绪与感情线：角色档案 + 场景里的人际动作 → 在场每个人各自的情绪；场景卡写的预期情绪算不出来时提示。
3. 都市题材词库：功能标签到事件的模板、都市爽点序列库、新类别"看戏"（R-APP-18）。

叙事层只组合引擎核心，不改核心代码。读者认同、叙事时间折算、习惯化恢复这些叙事假设都留在本层，写在下面"假设"一节。验证结果见 [validation/README.md](validation/README.md)。

## 命令

```bash
python -m emotion_os curve <输入.json> [--arcs arcs.json] [--minutes-per-chapter 6] [--foreknowledge 0.5] [--from N --to M] [--out 报告.json]
python -m emotion_os cast <角色与场景.json> [--minutes-between-scenes 30] [--out 报告.json]
python -m emotion_os sequences [--out 报告.json]
python -m emotion_os vocabulary
```

退出码 0 为成功，2 为输入格式错误；提示不影响退出码。

## 输入格式

`emotion-beats/1`（通用；novel-studio 的桥接脚本把章纲草稿转成这一格式）：

```json
{"version": "emotion-beats/1", "foreknowledge": 0.7,
 "beats": [{"id": "ch3", "chapter": 3, "unit": "u1", "primary": "conflict", "secondary": ["daily"],
            "payoff": null, "hook": "threat", "major": null, "romance": false,
            "systemDecisive": false, "public": 0.8, "antagonist": "对手", "partner": "感情对象"}]}
```

- `primary`、`secondary`：功能词表 v0 的章主功能（setup、bet、venture、win、conflict、setback、bond、daily、reveal、climax、aftermath、transition、other）。
- `payoff`：money、status、relationship、capability、victory 或 null；`hook`：question、threat、anticipation、reveal、emotion、none。
- `major`：romance_milestone、level_up 等；`romance`：本拍感情状态真实变化；`systemDecisive`：系统直接替主角决定结果。
- `foreknowledge`：读者握有对手不知道的底牌的程度。重生、隐藏账号这类设定取 0.6–0.9；可逐拍覆盖。

`reference-chapters/1`：novel-studio 参考库的 `chapters.json`，字段口径同上；可配 `--arcs arcs.json` 按剧情段分组。参考库规范化时不保留拆书原始批次的 `x` 字段，所以从参考库读入时感情推进与系统露角恒为假。

`emotion-cast/1`：见 `emotion_os/narrative/cast.py` 文件头的示例。人际动作有 humiliate（当众看轻）、win（当众赢）、bond_gesture（示好或维护）、help（帮忙）、reject（拒绝或断联）、reveal_identity（身份或实力曝光）、tease（打闹）、exclude（排挤），以及 custom（直接给 Event 字段，必须写 `who`，字段不合法按输入错误退出 2）。旁观者按各自好恶分流：讨厌赢家的旁观者出羡慕或怨而不是钦佩；对示好双方任一没有好感的旁观者不出“磕到了”。每个场景可写 `expect`：谁应有哪些情绪（类别 id）。

## 输出怎么读

读者曲线逐拍给四个数（0–1）：

| 字段 | 含义 | 来自 |
| --- | --- | --- |
| reward 兑现感 | 读者"得到了" | 本拍爽、解气、胜利感、幸灾乐祸、喜悦、自豪、心动等的峰值 |
| surprise 意外 | 读者"没想到" | 顿悟、惊讶、震惊的峰值 |
| tension 压力 | 读者"憋着" | 拍末憋屈、委屈、屈辱、义愤、焦虑、悬念的残余 |
| pull 牵引 | 读者"想往下看" | 拍末期待、希望、好奇、悬念、看戏的残余，加 wanting 池 |

另有 `habituation`（本拍兑现类型的习惯化乘数）、`charge`（拍末对对手的怒账）、`chargeBefore`（进入本拍时的怒账）、`top`（拍末最强的三种情绪，带中文分级词）、`templates`（这一拍展开成了哪些模板事件）。单元汇总给峰值位置、末值、峰终记忆（峰与末的平均）、单元末未清怒账。

## 提示

| 代码 | 条件 | 验证状态 |
| --- | --- | --- |
| EMO_WEAK_END | 单元峰值在前三分之二、收尾两拍不到峰值一半 | meili 上能区分真实与打乱章序（p=0），gaokao 上 p=0.067；只看标签的朴素分数同样能区分，不是引擎的增量；验证用的是约 13 章的剧情段 |
| EMO_FLAT | 连续 5 拍兑现、意外、压力、牵引都低于 0.3 | 区分不出；只作线索 |
| EMO_SUPPRESSION_LONG | 连续 4 拍压力 ≥ 0.35 且没有兑现 ≥ 0.5 | 区分不出；只作线索 |
| EMO_PAYOFF_FATIGUE | 同类兑现的习惯化乘数 < 0.5 | 真实章序反而更多（作者会把同类兑现连着排）；最容易误报，只作线索 |
| EMO_PAYOFF_UNPRIMED | 对决兑现或高潮章，进入这一拍时读者对对手没有怒账（本拍自带的施压不算铺垫） | 只有机制测试 |
| EMO_EXPECT_MISSING | 场景卡写的预期情绪引擎算不到 0.2 | 只有机制测试 |

提示只是线索，与 novel-studio 的 outline-check 提示同一性质：读稿定性，不按提示直接定问题等级。

## 词库：功能标签展开成什么事件

`python -m emotion_os vocabulary` 列出全部。要点：

| 标签 | 读者视角事件 | 主要情绪 |
| --- | --- | --- |
| conflict | 对手施压或当众看轻（义愤记账；有底牌时憋屈折减、出看戏） | 义愤、憋屈或看戏 |
| win | 按兑现类型取目标；status/victory 带对手受罚（解气）与对手失势（只在有怒账时） | 解气、爽、喜悦、幸灾乐祸 |
| climax | 对决顶点的威胁 → 逆境翻盘（兴奋转移放大） | 胜利感、解气、解脱 |
| setback | 受损或危机 | 挫败、憋屈、失望 |
| bond | 关系推进；major 为 romance_milestone 时为骤增（被感动） | 柔情、心动、被感动 |
| daily | 低强度打闹（重复会习惯化） | 玩闹欢腾、愉快 |
| reveal | 新信息改变理解 | 顿悟、惊讶（意外通道） |
| setup、bet | 铺垫或下注的前景 | 期待、希望 |
| venture、aftermath、transition | 事业进展、余波回落、过渡 | 满足、放松或几乎为零 |

系统直接替主角决定结果的拍，努力取 0.2：同样的大收获出自负而不是自豪（R-APP-13）。辅功能按 0.5 权重展开。

## 假设（自设，待标定）

1. 读者认同主角；读者画像为起点男频都市读者：地位 0.85、公平 0.75、财富 0.7、感情 0.65、能力 0.55、好奇 0.6；对对手好感 −0.7，对感情对象 0.6。
2. 叙事时间：每章折算 6 分钟引擎时间，章内事件间隔 1 分钟。开发书上 3–15 分钟对高潮定位几乎没有影响。
3. 习惯化自发恢复：重复计数按 8 章半衰恢复（Thompson & Spencer 1966 的习惯化判据之一）。只在叙事层改写计数，不改核心代码；但计数恢复到 1 以下后，引擎会把下一次同类刺激当新激发叠加，而不是按重复替换。这正是“恢复”的意思，也意味着叙事层改变了核心在长间隔上的合并结果。
4. 模板里的强度（新异、愉悦、目标影响）都是工程设定值。
5. 人物模块的好感更新系数（示好 +0.15×幅度、看轻 −0.2×程度、心动 +0.1×幅度）与吃醋门槛（心动底子 0.2）是自设值。
6. 新类别"看戏"的折减系数（憋屈 0.7、屈辱 0.6、委屈 0.5）是自设值；没有独立量表，文献支撑的是机制（Zillmann & Cantor 1977；Raney 2004 情感倾向理论）。

已知偏差（2026-12-06 人物样张批注时发现，作者定先记下，遇到影响判断的场景再改）：

1. 内疚、羞耻不随性格变化：不知悔改的人败露后内疚照样很高；独自回想亏欠时羞耻反而高于内疚。
2. 失去类事件给挫败的分量高于悲伤，看到心动对象向别人示好还会出惊吓。所以“黯然为主”的旁观反应排不到第一，即使把场景拆开也一样。

## 用在小说规划上的边界

- 叙事层只回答"按规划标签，读者大概会有什么情绪起伏、哪里可能平、哪里可能憋太久"。它不评文笔，也不替作者定节奏。
- 章纲还没写细时，曲线只反映标签。标签打错（例如把有小型揭晓的章标成 daily），曲线就跟着错。
- 新书的设定（重生、隐藏账号）对应较高的 foreknowledge。取值应和作者确认，默认 0.5。
