Task format: 2
Objective: ai-emotion-os v1.0：引入并扩展引擎，为 novel-studio 新都市书《重生高三，我的游戏账号上线现实》在规划层（卷纲单元、章纲、场景卡）提供情绪支撑——读者情绪曲线、人物情绪与感情线、都市题材词库；先在已拆完的两本都市书（gaokao 开发、meili 留出）上验证再给新书用。
Scope: 作者原话「我想引入并扩展ai-emotion-os，为novel-studio即将创作的都市类小说提供emotion相关的支撑」。2026-12-06 选项裁决：支撑对象三项全选「读者情绪曲线（推荐）, 人物情绪与感情线, 扩展都市题材词库」；接入「扩展放引擎，工作室加内部工具（推荐）」（通用能力放 ai-emotion-os；novel-studio 只加内部工具，不进作者技能菜单，不改共享审稿规则）；验证「用已拆完的两本都市书（推荐）」。
  允许改：ai-emotion-os 全仓（新增 emotion_os/narrative、CLI、类别、测试、文档）；novel-studio 新增 engine 侧桥接脚本、npm 脚本别名、docs/reference 说明页、对应测试。
  不做：不改 novel-studio 的技能、角色、审稿规则、冻结的 12 工具清单；不写新书目录 books/重生高三…/ 与 D1（另一会话正在做第1层设定）；不调用其他 AI 模型或其 CLI（NL 适配器的 claude_cli_call 不用）；不提交、不推送、不重新部署 Cloudflare 页面。
Success criteria:
  (1) `python -m emotion_os curve|cast|sequences` 以 JSON 进出可用；叙事层把功能标签/兑现/钩子/感情推进转成读者视角事件，输出逐章曲线与提示（平路、憋屈过长、同类兑现疲劳、怒账未清、单元虎头蛇尾）。
  (2) 人物侧：角色档案 JSON → 各自引擎；关系事件按视角分发；场景卡写的预期情绪与引擎预测不符时给提示；多女主的吃醋/心动可算。
  (3) 都市词库：都市爽点序列库带场景测试；新增类别只在评价结构独立且有文献时加，配语法规则与测试。
  (4) 验证：gaokao 上定参数，预测先写下（带时间戳与摘要）再跑 meili；对照基线（随机、朴素标签分）报告单元高潮定位，引擎不胜过朴素基线就如实写。
  (5) novel-studio 内部工具能对参考库作品与（将来）本书章纲草稿出报告；目标测试、lint、check:portability、test:baseline 通过。
  (6) ai-emotion-os 全量 pytest 通过；fresh-context 复审无 P0。
Verification: python -m pytest tests -q（输出写文件看退出码）；scripts/validate_urban_curve.py 复现验证数字；novel-studio `npm run emotion -- …` 实跑 meili；node --test 目标测试；npm run lint / check:portability / test:baseline。
Progress: 2026-12-06 诊断：引擎 v0.9（100 类，196 测试通过）；novel-studio 只到场景卡，章记录字段见 docs/reference/function-tags.md；参考库 .runtime/references/<work>/chapters.json 与 arcs.json（arcs 带 climax.chapter、turn.chapter，作留出标签，不作输入）。
  2026-12-06 实现完成：kan_xi（R-APP-18，101 类）、Event.foreknowledge（默认 0 时与改前输出逐项相同，复审用 300 组随机事件核对）；emotion_os/narrative（templates/reader/records/cast/sequences）与命令行；12 条都市序列；novel-studio `npm run emotion`（--work/--book/--cast）、emotion-bridge.mjs、docs/reference/emotion-curve.md、status.md 一节。
  2026-12-06 独立复审：1 条 P0（兑现重复展开）、7 条 P1（辅功能 climax 泄漏、参考库无 x 字段、对决没铺垫的高潮分支不触发、旁观当众赢不分好恶、恢复测试测不到恢复、M2 无基线、虎头蛇尾说法超出证据）、7 条 P2。全部已修，未修项：无（P2-15 桥接按章纲单元分组与验证分组不同，只在文档写明，不改分组）。修后 256 测试通过。
  2026-12-06 修后重跑：M1 引擎分位 gaokao 0.845、meili 0.774（修前 0.795），朴素 0.825/0.744，位置+朴素 0.918/0.828；M2 补朴素基线后，峰终与虎头蛇尾的区分力朴素标签也有，引擎无增量；meili 兑现疲劳真实章序多于全部打乱（p=1.0）。预测 P5 修后不成立，其余成立；两套数字都写在 docs/validation/README.md。
  2026-12-06 新书人物样张：novel-studio/.runtime/emotion/重生高三…/cast-sample.json（6 人 4 场景，数值为模型提议，未经作者确认），实跑 exit 0。
  NOT RUN / 未验证：novel-studio 全量 npm test（后台在跑，结果见交付回复）；真实读者数据对照；新书无第3层章纲，曲线未在新书上跑；人物档案数值与 foreknowledge 取值待作者定。未提交。
  2026-12-06 作者经选项批注人物样张（6 人）：卢定被栽赃看戏为主、戚果暗中在意（均保持）；丁苗旁观黯然不带敌意；卢定被戚果关心愧疚加被打动；姚蔓蔓害怕与挣扎；庞振败露惊慌与恼羞；先只做这 6 人；档案放进书的设定包（要等做第1层的会话停下再写，未写）。
  2026-12-06 批注带出的改动：人物模块加「败露」（exposed）与「她配」分流（失落事件）；核心 R-APP-19 三处（自己违规不生义愤、未来不确定威胁折减愤怒族、真实处境害怕时不报上头）。263 测试通过；两本书验证只有打乱组憋屈过长、平路均值小变动，已同步。样张实跑无「预期情绪算不出」；丁苗失落 0.24 仍排在惊吓、良性羡慕之后，庞振内疚 0.71 偏高（引擎的内疚不随性格变化）。
  2026-12-06 作者再定：档案现在写进设定包（已写 books/重生高三…/settings/06_情绪档案.json，未登记进 outline/settings.json 的分组，那是做第1层的会话正在改的文件）；丁苗场景拆两拍（已拆，失落仍排不到前面，记为已知偏差）；内疚羞耻不随性格先记为已知偏差；全书底牌程度 0.5；两仓提交并推送；.playwright-mcp 不动。
  2026-12-06 作者「都执行」：ai-emotion-os 快进合并 main 并推送（9392d89）。novel-studio 设定层已被书的会话冻结（v3），作者选「走一次设定修订把它登记进去」→ 回改单 C-04、settings-freeze v4（canonRevision 12），人物组加 06_情绪档案.md，工作台可读可搜；作者选「合并并推送，连立项提交一起上远端」→ main 快进到 99cd325 并推送（含书的会话的立项提交 1d7c4cf）。书目录里的冻结记录、回改单、outline/settings.json 未提交，留给书的会话。planning-verify 报 PLANNING_OUTLINE_REQUIRED（第2层未开始，原有状态）。
