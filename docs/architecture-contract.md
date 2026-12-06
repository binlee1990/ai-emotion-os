# ai-emotion-os 架构合同（v0.1）

> 方案栈主入口（唯一）。知识来源：[../research/人类情绪全景调研.md](../research/人类情绪全景调研.md)（下称「调研」，引用格式 §x.y）。
> 状态：v0.1 选定设计，2026-11 定稿。领域规则机检文件：[grammar/appraisal-grammar.yaml](grammar/appraisal-grammar.yaml)。
> 任务状态：[../.tasks/emotion-os-v0.1.task.md](../.tasks/emotion-os-v0.1.task.md)。

**阅读路线**：实现者读 §1→§4→§5→§7；评审者读 §1→§6→§7；只想要结论的读 §1 和 §8。

---

## 1. Purpose

- **目标**：把调研建立的知识基础（事件类型学 §2、情绪体系 §3、强度因子 §4、领域机制 §5、工程综合 §6）实现为一个可计算、可测试的情绪引擎 Python 库 `emotion_os`，用调研场景验证「事件→情绪」映射的可用性（调研附录建议的原型验证）。
- **成功标准**：见任务合同 Success criteria；核心可观察判据是场景测试——引擎对调研 §6.2 主对照表取样的场景输出与调研预测一致。
- **不可牺牲项**：
  1. **评价先行**（§6.3.1）：情绪由「事件×主体目标/标准」的评价产生，任何地方不得退化为「事件关键词→情绪」直查；
  2. **双表示**（§6.3.2）：类别（可读、中文可分级）与 4D 维度（愉悦/唤醒/支配/意外性，§2.2 Fontaine）并存，类别是软激活而非排他标签（§3.1 建构论证据）；
  3. **强度独立乘法结构**（§6.3.3）：事件因子×个体因子×状态因子；
  4. **理论不可知**（§7.1）：不把任何单一理论硬编码为真值，映射表可替换。

## 2. 现状与输入

| 项 | 事实 |
|---|---|
| 已有 | 调研.md（64KB，~60 一手来源核验）为唯一知识源；git 仓库干净 |
| 无 | 任何代码、schema、词表、测试 |
| 输入接口 | 调用方构造结构化 `Event`（§4.1 schema）；v0.1 不做自然语言解析（外部适配器职责，见 §8 未决项） |

## 3. 参考系统与可迁移模式（S3）

来源均为调研 §6.1 引用的公开学术系统（published academic systems，观察其机制而非复制代码）：

| 系统 | 可迁移机制 | 不迁移的部分 |
|---|---|---|
| GAMYGDALA (Broekens et al. 2016) | 「目标注解事件」输入接口；onset/decay/mixing 动力学；类别→PAD 输出双通道 | 仅 OCC 子集 16 情绪（无 SEC 评价、无心情层、无中文语境词） |
| ALMA (Gebhard 2005) | 情绪（秒-分）/心情（时-天）/特质（终身）三层；BigFive 人格参数化 | OCC+PAD 固定映射不可替换；无安全框架、无强度乘数模型 |
| EMA (Gratch & Marsella 2004) | 评价-应对完整推理闭环（重评改评价、应对改环境） | 需要完整计划表示，过重；v0.1 只取「重评=改评价向量」这一操作语义 |

**合成**（本设计在三者之上、来源为调研各章）：SEC 四检查评价器（§2.1）＋OCC 三分支判定（§2.3）双骨架；§6.2 主对照表作为映射规范；强度乘数（§4.1–4.3）；安全框架开关（§6.3.4）；中文分级词表（§3.3）。

## 4. 选定架构（S4）

### 4.1 管线与数据流（调研 §6.1）

```
Event(schema: §2.5 11大类 + SEC 子维度字段)
  → Appraiser  评价器: SEC 四检查 → AppraisalResult；OCC 三分支判定
  → Generator  情绪生成: 家族评价器(§6.2 映射) → 类别激活集
                原型 4D 混合 → 维度通道; 强度乘数 → intensity
  → Dynamics   动力学: 情绪层(onset/peak/decay, 惯性, 习惯化/敏感化)
                心情层(慢速EMA) ; 唤醒残余(兴奋转移 §1.5.2) ; 峰终记忆评分
  → Regulation 调节: 重评(改评价向量) / 抑制(掩表达留体验+代价) ; 调节力=人格×状态
  → Expression 表达: 中文分级词表 + 4D 坐标双通道输出; 混合情绪可读描述
```

### 4.2 模块与 I/O 契约

| 模块（包） | 输入 | 输出 | 依赖 |
|---|---|---|---|
| `emotion_os.core` | — | `Event`、`AgentProfile`（目标/标准/BigFive/调节力/敏感化史）、`EmotionEpisode`、`AffectState`（三层） | 无 |
| `emotion_os.appraiser` | `Event × AgentProfile` | `AppraisalResult`（SEC 维度 + 归因 + OCC 分支 + 安全框架判定） | core |
| `emotion_os.generation` | `AppraisalResult × AgentProfile × AffectState` | `list[EmotionEpisode]`（类别 id、激活、4D、强度、行动倾向、wanting/liking 双通道标记 §6.3.6） | core |
| `emotion_os.dynamics` | `episodes × AffectState × dt` | 更新后的 `AffectState`（衰减/惯性/心情 EMA/习惯化/峰终记忆值） | core |
| `emotion_os.regulation` | `AppraisalResult/AffectState × 策略` | 调节后的评价/状态（重评先于生成，抑制后于生成） | core, appraiser |
| `emotion_os.expression` | `AffectState` | `ExpressionOutput`（top-k 类别中文词+强度档、4D 聚合坐标、混合描述） | core |
| `emotion_os.engine` | 全部 | `EmotionEngine.process(event, dt)` 单入口编排 | 全部 |

规则：上下游只经由 dataclass 契约通信；类别注册表（id/中文/英文/家族/4D 原型/行动倾向）是 generation 与 expression 的共享单一来源，放 `emotion_os/generation/catalog.py`。

### 4.3 关键数据结构（决策级，字段实现见代码 docstring）

- `Event`：类别（A–K 枚举）、指向（谁受影响/谁造成/故意性）、目标影响 `dict[goal_id, Δ]`、期望违背、概率、紧迫、可控性提示、可逆性、新异性、内在愉悦度、道德信息（违范/美德×严重度）、社会比较信息（方向/应得感/好恶）、联结变化（骤增/断裂/渐变）、审美信息（巨大感/美/卓越）、安全框架 0–1、虚构性 0–1、时间指向。
- `AppraisalResult`：SEC① 新异性/内在愉悦/目标相关；SEC② 归因(对象+故意)/结果概率/期望背离/促进-阻碍/紧迫；SEC③ 控制/力量/调整；SEC④ 内/外标准；派生 `occ_branch`（consequences/prospects/agency/attraction/fortunes-of-others 复合判定）。
- 类别目录：≥50 类别（v0.1 实现 82 条，v0.2 增至 88 条），覆盖调研 §3.3 各情绪家族（混合情绪不设独立家族，由软激活并存表达，如「又好气又好笑」）+ 9 个中文特有词（委屈/解气/爽/憋屈/心疼/意难平/破防/麻了/磕到了），每条含 4D 原型与强度分级锚点。

## 5. 领域规则（S5）

规则全文（含正例/反例/检查方式）：[grammar/appraisal-grammar.yaml](grammar/appraisal-grammar.yaml)，机检 G3。规则与缺陷的对应（违反→可观察缺陷）：

| rule_id | 规则 | 违反的可观察缺陷 |
|---|---|---|
| R-APP-01 | 愤怒=高相关+他人故意+阻碍+高控制（§2.1） | 同型事件低控制时误报愤怒（应为恐惧/悲伤，§2.5 C） |
| R-APP-02 | 解气=先前对该违规者的义愤+其受罚（§2.5 E，de Quervain 2004；受罚方经 `justice_target` 与记账匹配） | 无先前义愤也产生解气；罚错对象产生解气而非内疚 |
| R-APP-03 | 羡慕按应得感×控制分流良性/恶意（§3.3 van de Ven；恶意记账跨事件提升对该对象的幸灾乐祸） | 高应得上行比较误判为恶意羡慕（应为上进动机） |
| R-APP-04 | 安全框架内恐惧享受呈倒 U（§5.1） | 恐怖场景输出纯恐惧无享受，或高强度仍线性享受 |
| R-APP-05 | kama muta=共享关系骤增触发、短时程（§1.5.8） | 渐进亲密也触发感动（应为温情）；感动持续数小时 |
| R-INT-01 | 强度乘法结构，相关性为零→情绪为零（§1.1） | 与主体无关的事件产生情绪 |
| R-INT-02 | 损失厌恶不对称（§4.1） | 同幅度得失情绪强度对称，高估乐/低估痛 |
| R-DYN-01 | 情绪分钟级衰减、心情慢速 EMA（§4.4） | 单层状态：哀伤永不过期或心情逐事件震荡 |
| R-DYN-02 | 记忆评分≈峰+终，时长忽视（§1.5.10） | 时长加权评分低估 BE 结局的意难平 |
| R-EXP-01 | 表达=类别词+4D 双通道（§6.3.2） | 无法表达「又好气又好笑」类混合（§3.4） |

## 6. 关键取舍与反例（G2/G11）

| # | 分叉 | 选定 | 依据 | 反例（何时该改） |
|---|---|---|---|---|
| 1 | 语言：Python / TS / Java(GAMYGDALA 系) | **Python 3.11+，零第三方运行时依赖** | AI 生态互操作、pytest 验证、可嵌入 | 若需浏览器端实时运行，再增 TS 编译目标 |
| 2 | 映射知识放哪：外部 YAML 规则引擎 / 代码内数据表 | **代码内数据表+规则函数**（typed、可直接单测），grammar YAML 为设计层合同 | v0.1 无运行时配置消费者；YAML 加载层无收益（用户规则：同一事实单一维护源） | 出现「用户自定义情绪体系」需求时，把目录外置为数据文件 |
| 3 | 评价粒度：完整 SEC 12+ 子维 / 判别性核心维 | **核心 ~14 维**（足以区分目录内类别，§6.2 主表所列） | 维度数超过映射判别需要只增复杂度 | 新类别判别不开时加子维 |
| 4 | 类别激活：排他标签 / 软激活向量 | **软激活**（建构论 §3.1；27 类+梯度 §3.2） | 混合情绪普遍（又爱又恨） | 需要硬分类输出时在表达层取 argmax，不改内部表示 |
| 5 | 动力学：仅情绪层 / 三层 | **三层**（ALMA 模式，§4.4） | 心情/特质时间尺度不可混 | — |
| 6 | 情绪生成时机：事件驱动即时 / tick 驱动 | **事件驱动生成 + tick 驱动演化** | 与真实「激发→峰→衰减」一致（§4.4） | — |

**G2 反例集**（设计判断的直接反例测试，进单元测试）：
- 反例-1（评价先行）：`葬礼` 事件对无丧亲目标关联的 agent 产生任何情绪 → 违反 R-INT-01，缺陷在把事件类别当相关性。
- 反例-2（强度）：期望违背=0 的同幅度收益，与意外收益同强度 → 违反 RPE 机制（§1.5.3）。
- 反例-3（安全框架）：safety_frame=0 时恐怖事件仍输出「享受」→ 违反 R-APP-04，良性受虐前提是安全确认（§4.3）。

## 7. 验收与验证

| 门 | 判据 | 工具 |
|---|---|---|
| V1 结构 | 图 spec 通过 validate；节点出条件全部有证据 | task_graph.py |
| V2 规则 | grammar 每条 ≥2 正例 ≥1 反例 | `grammar_fitness_test.py --grammar docs/grammar/appraisal-grammar.yaml` |
| V3 引用 | docs 内 markdown 链接无死链 | `variance_diff.py --reference-graph --doc-root docs` |
| V4 行为 | pytest 全量 0 失败；含单元（SEC/OCC/强度/动力学/调节/词表）+ 场景测试 | `python -m pytest tests/ -q` |
| V5 场景 | ≥6 场景（打脸、恐怖倒U、重逢/渐进对照、BE 峰终、悬念复合、羡慕分流、RPE——§5、§6.2 取样；v0.3 增运动/社交：沾光/切割/绝杀兴奋转移（含残余窗衰减反例）/跑者高潮/已读不回/热搜义愤→解气——§5.6–§5.7）断言类别与强度关系 | 同 V4 内 `tests/scenarios/` |
| V6 复审 | fresh-context 复审对「实现 vs 调研主张」无 P0 意见 | 独立子代理 |

## 8. 未决项与接续点

- 自然语言→`Event` 适配器（LLM 结构化输出）未做——v0.1 输入为结构化事件，是刻意的接口边界。
- 领域强度量化参数：倒 U 顶点 v0.3 已由 OSF 数据实证标定（见下方参数标定状态）；习惯化速率仍缺单一实证常数，v0.1 取可调常数并在代码标注「待标定」。
- 中文词表正式度/场合分级（v0.6 已做，表达层「强度×语域」双维完整）：单语域轴三档 formal（书面/对外正式）/ neutral（默认=v0.5 行为不变）/ colloquial（口语/对内私下），`Expressor.describe(register=...)` 与 `graded_word(..., register=...)` 透传，未覆盖类别显式回退 neutral。覆盖 30 条梯（17 formal + 13 colloquial，28 个去重类别，「语域差异显著+高频」；formal 避口语/网络语、colloquial 避书面成语腔；复审后补 fear/dread formal 梯消除「发怵」口语标记词经回退泄漏进 formal 场合的不自洽）。**标注性质**：正式度判定为语言常识自设，无语言学实证——2026-11-09 检索（google/jina 中文）未找到汉语情绪词语域/正式度分级的规范研究（AANC 为年龄差异维度、极性词库无正式度轴）；调研附录「需专门语言学补充调研」仍成立，当前为工程近似（lexicon.py docstring 同款声明）。
- wanting/liking 双通道 v0.1 只做类别级标记（§6.3.6），不建独立动机环路。
- v0.2 候选（复审 P2 遗留）：调节力并入状态项（v0.2 已实现）；下行比较「优越/安慰」（v0.2 已实现）；安全框架平滑过渡（v0.2 已实现）；wanting/liking 独立动机环路（v0.2 以双池+「上头」实现）。
- **参数标定状态（2026-11 检索核验+复审修正；v0.3 更新）**：λ（T&K 1992 拟合 2.25；Walasek et al. 2024 风险情境元分析≈1.31；Neumann & Böckenholt 2014 品牌选择 1.49–1.73；Brown et al. 2024 激励实验汇总 1.955——代码取 2.0 从 Brown）、兴奋转移残余窗（Zillmann 1971「3–5 分钟」强残余，半衰期 10min 与之一致）、情绪惯性 lag-1 0.20–0.33（Kuppens 2010）已附出处；**倒 U 顶点已实证标定（v0.3）**：Andersen 2020 OSF 开放数据（osf.io/43hzk）复现 LME（β_lin=0.671、β_quad=-0.044，论文报告 -0.05；mot/gender/age 效应均一致）→ 顶点 Likert 7.55/9，换算 fear_engine=likert/9 → `FEAR_ENJOYMENT_PEAK=0.84`，复现脚本 `scripts/fit_fear_enjoyment_peak.py`（LME 主口径需 statsmodels，另有零依赖 OLS+位置固定效应回退口径 0.71 同区段）；**习惯化无单一每步衰减率**（文献为双时间尺度：自主反应数次内衰减+LPP 保持至 60–90 次）——维持自设值并已在代码注明。
- **来源勘误（对照调研.md）**：Rozin 等「良性受虐」一文年份为 **2013**（调研写作 2023）；Redelmeier 2003 结肠镜研究发表于 ***Pain*** 104:187-194（调研来源表已正确，§1.5.10 行文未标期刊）。
- **v0.1→v0.2 行为变更记录**：审美事件相关性基线 0.35→0.45（appraiser/mapping；依据 §3.3「审美以内在愉悦度为主导」并使 chills 阈值可达）；同刺激重复呈现由「残余叠加」改为「替换不叠加」（升级/惯性保留给新激发——习惯化与惯性的机制边界）。
- **v0.2→v0.3 行为变更记录**：①`FEAR_ENJOYMENT_PEAK` 0.30→**0.84**（mapping；OSF 数据实证标定替换自设值——旧值语义为「几乎不怕才最爽」，与数据相反：享受峰在恐惧 7.55/9 处、极高恐惧才回落；恐怖场景测试档位与断言随之更新，下降段经 urgency=novelty=1.0、control_hint=0 的管线可达）。②**process 时序修复**（engine；复审 P2 深挖发现的正确性缺陷）：v0.3 前 `dt_minutes` 只在 integrate 推进时钟（onset 标记），生成（读残余激活/唤醒残余/对象记账）发生在时钟推进之前——事件间隔从不参与衰减，兴奋转移在任意久远的前置后仍全额放大（残余半衰期形同虚设）。修复为 process 开头先 `dynamics.tick(state, dt)` 再评价生成，integrate 不再重复推进。受影响测试按机制语义重校：BE 意难平改为 BE/HE 对比断言（30min 间隔余韵 ×0.94 后仍显著）；兴奋转移新增残余窗衰减反例（120min 后转移≈0，R-DYN-03 边界此前无 formal check）。
- **跨事件实体规范化（v0.3 发现，v0.4 已修）**：charges/jie_qi 的对象匹配是字面等值（引擎层语义不变）；LLM 对同一实体输出不同写法（`主管` vs `supervisor`）的失联由适配器层 `EntityResolver` 双防线处理——`NLEventAdapter.adapt` 注入已见实体名单（LLM 复用写法，主防线）+ parse 后别名/已见归一（兜底，别名表用户注入；不做模糊匹配——错归一会让惩罚落到无辜对象）。真实 e2e 验证：claude 侧 roster 注入下事件2 直接复用 `justice_target=主管` → 解气触发。已知边界：`stimulus_key` 不归一（LLM 写法漂移时习惯化计数静默失效）。
- **goal id 契约化（v0.4 复审观察，v0.5 已修）**：LLM 抽取自由格式 goal id（如「方案获认可与署名」）与 profile 目标词表失联 → R-INT-01 正确归零但静默失联。`NLEventAdapter` 增 `goal_ids`/`goal_aliases`——adapt 时把主体目标词表注入抽取 prompt（真实 e2e：claude 与 codex 输出键全部落回 `esteem`），parse 后别名映射（映射后同键同号取绝对值更大者、异号叠加），表外键保留原样 + warning 可见化；引擎语义不变。附带（同轮真实输出实证）：parse 对 null 值宽容为省略（codex 实测 `"novelty":null`——LLM 常用 null 表达省略，此前报「非数值」错误）。
- **v1.0 叙事层（2026-12-06，为 novel-studio 都市新书的规划层提供情绪支撑）**：新增 `emotion_os/narrative`（读者曲线、人物情绪、都市爽点序列库）与命令行 `python -m emotion_os`；类别目录 100→101（+kan_xi 看戏，R-APP-18：底牌在手时被贬低，憋屈转为等对方出丑，义愤照常记账）；Event +foreknowledge（默认 0，旧构造零破坏）。叙事假设（读者认同、每章 6 分钟、习惯化 8 章半衰自发恢复）只在叙事层，不改核心动力学。验证：两本已拆都市书上高潮定位分位 0.845/0.774（随机 0.5），不胜过「兑现标签+位置」朴素基线，去掉跨章动力学几乎不变；峰终与虎头蛇尾能区分真实与打乱章序，但朴素标签同样能区分，引擎在这两项上没有增量；兑现疲劳提示在真实章序上反而更多（docs/validation/README.md，含独立复审后的四处修正）。人物样张批注带出三处核心修正（R-APP-19：自己违规不生义愤、不确定的未来威胁不算已发生的阻碍、真实处境里害怕时不报上头），修正前的全量测试不受影响。说明 docs/narrative-layer.md；规则 R-APP-18、R-APP-19、R-NAR-01..03。
- 儿童发展、临床谱不在范围（调研 §7）。
- **v0.8 候选缺口（2026-11-09 深度调研结论：11 类原子闭集站得住——SEC×OCC×CRT 交集归纳，Scherer 本人立场是维度空间无穷（Moors 2014），文献无多于 11 的原子事件大类清单；爽点是跨事件序列模式非原子类型，由机制层承载（R-APP-02 解气链、R-DYN-03 兴奋转移、R-APP-05 kama muta、峰终），已在可视化「爽点图谱」页 12 序列真算呈现）。同日评审（文献支撑×引擎一致性×增量价值）后用户拍板**全建 5 项，v0.8 已落地——事件大类闭集不动（5 项均为既有类的子信息/复合信号扩展，非新原子类），类别目录 88→93：**
  1. **被排斥（Williams 2007/2009 需求威胁模型）→ BondInfo.excluded**：来源可为群体/陌生人（无需既有关系，与 break_up 特定关系断裂互补）；反射性疼痛（social_pain/loneliness）+ 新类 invisibility（被无视感，定性访谈核心主题）+ 反思性分流（power<0.4 且排斥重 → 反社会路径 anger 增量；四需求折算为单一强度锚，细分需求记账不预建）。R-APP-06。
  2. **嬉戏/玩闹（Panksepp PLAY）→ PlayInfo(level, partnered)**：新类 play_joy（玩闹欢腾，rough-and-tumble 躯体-社交欢乐，amusement 只覆盖幽默子集）；社交加成（有伴>独玩）+ 安全框架坡道（真痛不是玩）。R-APP-07。
  3. **性/欲望域（Panksepp LUST）→ BondInfo.desire**：新类 craving（渴望，wanting=0.95 主导——朝思暮想/心痒难耐的动机结构）；与 heart_flutter（惊喜性吸引）分流；残余 wanting 池放大（异地思念叠加）。**内容边界：建模欲望的动机结构，不建显式性内容类别。**R-APP-08。
  4. **目标冲突/两难（Larsen 2001 正负并存）→ ambivalence 复合检测**：双通道——评价输入层（正负 goal_impacts 双侧显著；等强对消 conduciveness=0 时这是唯一信号）+ 输出层（正负类别激活均>0.35，排除 boredom/numb/confusion 背景态——「温情+无聊」不是矛盾）；平衡度加权。R-APP-09。
  5. **近失效应（Clark 2009/2010 赌博神经证据）→ Event.near_miss**：新类 bu_gan_xin（不甘心，wanting=0.85——差一点比差很多更想再来，近失与真赢激活相似）；再试驱动经 wanting 池注入（可复合「上头」）。R-APP-10。
- **v0.7→v0.8 行为变更记录**：类别目录 88→93（+invisibility/play_joy/craving/ambivalence/bu_gan_xin，中性梯各 2–3 档；语域梯不覆盖、回退 neutral——新类无显著语域差异标记；ambivalence 半衰期单独覆盖 30 分钟——epistemic 族默认 5 分钟对决策性撕扯过短，自设待标定）；Event schema +play(PlayInfo)/+near_miss、BondInfo +excluded/+desire（全部默认值，旧构造零破坏——163 既有 + 15 新增 = 178 测试全过）；mapping 新增 5 块（_sadness 排斥、_love craving、_joy play_joy、_prospect near_miss、_composites ambivalence+排斥反社会路径）；appraiser 新增 3 项内隐需要锚（归属-排斥/欲求-渴望为 0.3+0.7×强度同 bond 惯例；嬉戏-play 为 0.3+0.5×level——玩伴态度传导不建：借用 affects 会误触共情折扣，partner 字段留待真实需要）。
  **复审修正（V6 fresh 复审无 P0，P1 两项 ambivalence 语义缺陷实测复现后修复）**：①输出层通道原按全目录效价取负侧，把 po_fang（效价 -0.3，由 kama_muta>0.75 同事件点燃）当作负侧——「久别重逢→被感动+破防」被误报满档矛盾；修正为只统计家族评价器直出（pass1_keys 结构传入，黑名单不可枚举派生类）。②输入层通道原读 goal_impacts 原始值、绕过目标重要性加权——对无该目标的主体（引擎评价向量说「纯促进」）仍报矛盾，违反评价先行；修正为按 goal_importance 加权（与 conduciveness 同口径）。③输出层通道补两条测试（深爱之人的错待→心动与委屈并存报矛盾；久别重逢→po_fang 派生类不作负侧的回归钉）。
  **已知边界（复审 P2 记录，未修）**：排斥反社会路径为双硬阈值（excluded>0.4 且 power<0.4）的陡峭开关且与疼痛同帧即发（Williams 反思阶段是继发过程，敌意累积现靠 anger 半衰期承载）；悬念场景恐惧+希望经输出层通道可报 ambivalence（与 suspense=恐惧+希望复合的既有语义重叠，边界未分界）；near_miss 不检查 conduciveness 符号（「赢了且差一点」会同时出 joy+不甘心，依赖调用方守约——与 justice_restored 同风格）；craving 效价 0.15（受挫渴求的负性分量）为待标定自设值。
- **v0.9 候选缺口（2026-11-09 情绪类别层深度调研：「同理」上轮事件层调研——93 类 vs 全部主流清单逐项对照：Cowen & Keltner 27 覆盖 26/27、GoEmotions 27 全有对应、HUMAINE 49 主体覆盖、大工本体 21 小类全有对应、Plutchik 8 原色覆盖 7/8（trust 为架构决定：态度通道承载，OCC 同归对象属性）。**结论与事件层同构：十二家族枝干与全部清单同构、站得住，缺的是评价结构独立的叶子类别**。评审拍板建 7 项，93→100：**
  1. **屈辱 qu_ru**（Izard 羞耻-屈辱并列 / HUMAINE / Torres & Bergner 2010/2012 评价结构：公开+他人施加+不应得+无防御+地位降；「情绪界的核弹」，预测自杀意念）→ Event +public_setting；与 wei_yuan 分流（委屈无需公开场合）。R-APP-11。
  2. **仇恨 chou_hen**（OCC 复合[悲+谴责]/HUMAINE；区别 anger 当下性[分钟级]与 resentment 可衰减性——态度化持续，半衰期单独覆盖 120 分钟）→ 不可逆伤害×施加者×态度极负×charges 加成。R-APP-12。
  3. **自负 ao_man**（Tangney & Tracy 双型自豪 hubristic：归因「我了不起」全局稳定自我 vs「我做得好」具体行为）→ 低努力自归因成就作全局归因代理，与 pride（effort 加权）天然分流。R-APP-13。
  4. **错失恐惧 fomo**（Przybylski 2013 ★ 独立量表，被引 8600+：SDT relatedness 受挫的负性状态）→ Event +fomo（他人正在获益而自己缺席）×窗口×不可及感；wanting=0.7（刷新/赶去在场驱动）。R-APP-14。
  5. **崇拜 chong_bai**（Cowen 27 的 adoration——27 类中引擎唯一未建项）→ AestheticInfo +devotion：对象属性第三型（skill→钦佩/virtue→崇高/devotion→对象存在本身的敬仰爱慕）。R-APP-15。
  6. **自怜 zi_lian**（HUMAINE self-pity：受害感+无人援助的自我沉溺）→ 委屈×被无视/孤独×低控制的复合；与 wei_yuan 分流（委屈是状态，自怜是状态的自我聚焦放大）。R-APP-16。
  7. **物哀 wu_ai**（HUMAINE 收录 mono no aware：无常觉察的审美化哀愁）→ Event +transience（将逝觉察）×美好分量；与 nostalgia 分流（past-已逝回望 vs 当下-将逝觉察）；效价 -0.15 微负偏甜（品味性悲伤）。R-APP-17。
  **折入路径（文献有出处、引擎决定不建类）**：trust/approval/disapproval→态度通道（attitude_toward，OCC 对象属性）；optimism→hope 特质化（hope+joy 双拼自然涌现）；greed→wanting 池机制；saudade/limerence→craving+nostalgia 复合（文化特异词不单列）；flow→持续态与分钟级发作模型有张力，J/审美族承载不建类。
- **v0.8→v0.9 行为变更记录**：类别目录 93→100（+qu_ru/chou_hen/ao_man/fomo/chong_bai/zi_lian/wu_ai，中性梯各 3 档；chou_hen 半衰期单独覆盖 120 分钟）；Event schema +public_setting/+fomo/+transience、AestheticInfo +devotion（全默认值零破坏——178 既有 + 18 新增 = 196 测试全过）；mapping 新增 7 块（_anger 屈辱+仇恨、_fear 错失恐惧、_self_conscious 自负、_aesthetic 崇拜+物哀、_composites 自怜）；appraiser 新增 2 项内隐需要锚（连接-fomo 0.3+0.5、意义-transience 0.35+0.5）；grammar +7 规则（R-APP-11..17，23 条全过）。
  **复审修正（V6 fresh 复审无 P0，P1 两项实测复现后修复）**：①仇恨态度门原为 `_b01(0.3-att)` 软坡（陌生施加者单次伤害即产 0.34 仇恨，违背「态度极负」主张）——改为硬门 `_b01((-att-0.2)/0.5)`（att≤-0.2 起坡/-0.7 饱和），补态度隔离测试；②物哀美好分量原为 0.2 地板+0.4 底放大器（纯损失终结+transience 出 0.406 物哀，违背 R-APP-17 自家反例）——改为必要乘法门 + past 指向门（past 归怀旧不双出），补「有将逝无美好」回归钉；③自负高努力段硬归零（effort>0.75——两型竞争构念而非叠加）；④FOMO 场景抑制无聊（缺席焦虑是高投入态，价值枯竭前提不成立）；⑤崇拜 affects=self 时不出（自我崇拜语义未定义）。
  **已知边界（复审 P2 记录）**：qu_ru 的「他人施加」由 moral.violator 承载、缺失时与 wei_yuan 同款宽松（调用方守约，注释已挑明）；zi_lian 断言裕度依赖默认人格常数（0.19 vs 0.15，常数漂移易碎）。
