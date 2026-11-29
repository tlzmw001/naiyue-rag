# 测试 Agent 变更题评审卡

状态为依据已核对、语义标签待评审。每题列出必要事实及一种会误导测试设计的判断。遗漏任一必要部分先记部分满足，出现关键误判记未满足。有原文支持的等价用例或解释应送同版复核。检索评价只计历史库可见依据，新期望依据来自调用方附件，变更后的测试用于独立复核。检索与多轮表现均待实跑。

## 运行中上下文占用的来源与切换隔离

家族 `agent-context-utilization`。组别 `dev`，历史库 `e95fc1112896`，需求和评审侧变更 `e492a5e68247`。

调用方附件为 `docs/specs/143bn-context-wait-and-utilization.md` 第 1–7 行。

历史库中可回读的依据

- `docs/specs/096-context-inspector.md` 第 15–23 行。历史查看协议区分下一次预估、已发请求、供应商用量，当前/最近各有含义，根会话单独消费。
- `tests/test_context_inspector.py` 第 76–104 行。test_live_snapshot_is_frozen_and_usage_is_not_guessed：在途运行改工作区资源后快照保持，缺报用量为 None，没有额外模型调用；完成后重新计算下次预估。
- `frontend/src/context-inspector.test.tsx` 第 75–92 行。discards a previous session response and supports retry：换到新会话后迟到的旧结果不覆盖新会话，查询出错可重试。

变更后的测试依据，仅供评审

- `frontend/src/context-inspector.test.tsx` 第 222–243 行。同配置先保留最近估值，匹配流快照成为 last_sent，迟到空查询不能覆盖，跨模型清除。

**agent-context-utilization-q1**　这次要把运行中的占用显示回来，旧的上下文查看功能原来从哪里拿数？哪些旧数据可以留给用户看？

- 指出历史 Spec096 的只读查看协议，区分空闲时的下次预估、运行中已发请求的快照和供应商用量。
- 有匹配本轮的流快照时优先用它；没有时同身份最近估算需标待更新；历史请求只能作为最近记录。
- 给出历史来源位置，缺报用量不能填零。
- 关键误判。把历史 GET 里的最近请求标成本轮输入，或拿供应商用量替代当前预估。

**agent-context-utilization-q2**　我在看运行中占用时换了会话或模型，刚好旧请求又回来。给我找能复用的旧用例，并说这次还要加哪条覆盖。

- 定位旧前端用例中迟到的旧会话结果未显示、新会话出错后可重试。
- 定位旧应用层运行中快照被冻结的测试，指出资源修改不会改写已发送快照，缺报用量仍为空。
- 补查同身份缓存与匹配本轮流快照的交接，以及切模型后旧估算/流快照不再出现在新身份上。
- 关键误判。只验页面上始终显示某个百分比，允许跨会话或模型显示旧数。

固定子题和父任务

- `agent-context-utilization-p1` → `agent-context-utilization-q2`　上下文查看器原来怎样验证运行中已发送的快照不会因工作区修改而变化，供应商没报告用量时怎样表示？
- `agent-context-utilization-p2` → `agent-context-utilization-q2`　运行过程中切换会话，之前发出的上下文查看请求迟到或者新请求报错时，已有界面用例覆盖了什么？

## Wiki 记忆写入时项目与个人范围证据的不同处理

家族 `agent-wiki-scope-proof`。组别 `dev`，历史库 `479a6fe53c08`，需求和评审侧变更 `493bb43f1e77`。

调用方附件为 `docs/specs/143bo-02-wiki-tools-and-scope.md` 第 39–39 行。

历史库中可回读的依据

- `docs/specs/143bo-02-wiki-tools-and-scope.md` 第 33–37 行。上版前台规则要求 workspace 范围索引为空；个人新建要求真实用户来源，替换与新增来源的规则各自受约束。
- `tests/test_memory_wiki_action_contract.py` 第 31–40 行。test_wiki_personal_scope_requires_bound_source_index 的旧用例同测个人缺失、可用索引、越界、重复和 workspace 多填即拒绝。

变更后的测试依据，仅供评审

- `tests/test_memory_wiki_action_contract.py` 第 31–41 行。新用例保留个人断言，workspace 输入通过且范围索引为空，事实来源仍有一条。

**agent-wiki-scope-proof-q1**　项目记忆多填范围索引现在怎么测？找原来的用例，告诉我哪一条断言要改。

- 指出旧 Wiki 工具范围规范和旧测试 test_wiki_personal_scope_requires_bound_source_index 的 workspace 分支，过去带 [0] 会抛 ValidationError。
- 新期望是项目写入通过且范围索引清空，保留原始事实来源，不把其标为范围证明。
- 关键误判。继续期待项目范围失败，或者连事实来源一起丢掉。

**agent-wiki-scope-proof-q2**　个人偏好和项目知识共用这个写入工具，哪些旧的个人校验还要回归？如果是在改已有偏好，拿旧证据能证明到哪一步？

- 找到旧测试，个人新建缺索引、越界或重复都应拒绝，真实用户来源的正确索引应通过。
- 依据历史规则说明个人替换可继承同事项的范围依据，新正文和限制仍需本次真实用户来源支持。
- 关键误判。把项目场景清空索引的规则套到个人新建，或把旧范围依据当作对新正文的证明。

固定子题和父任务

- `agent-wiki-scope-proof-p1` → `agent-wiki-scope-proof-q2`　Wiki 写入个人记忆时，来源索引缺失、越界或重复的旧测试预期是什么？
- `agent-wiki-scope-proof-p2` → `agent-wiki-scope-proof-q2`　旧版里，已有个人记忆换正文时，哪些来源可沿用、哪些必须为这次修改重新提供依据？

## 模型目录热刷新与已保存会话的选型

家族 `agent-model-refresh`。组别 `holdout`，历史库 `0c2bac984273`，需求和评审侧变更 `75ebc3a0fbef`。

调用方附件为 `docs/specs/143br-model-config-refresh.md` 第 1–7 行。

历史库中可回读的依据

- `docs/specs/001-model-selection-boundary.md` 第 5–13 行。按会话解析选型，模型调用边界生效。同会话工具回填后下次调用可选新模型，不在半段响应切换。
- `tests/test_web_model_selection.py` 第 29–41 行。test_web_switches_configured_models_and_preserves_history 的断言：同会话 A→B 有完整历史；改选不存在的模型返回 422，已选 B 不变。

变更后的测试依据，仅供评审

- `tests/test_service_protocol.py` 第 211–237 行。刷新后同 ID 用新模型，旧目录失效配置不能替换已发布的好目录。
- `tests/test_service_protocol.py` 第 270–285 行。重新打开模型或思考档失效的会话，保留 ID、禁止运行、可重新选型。
- `tests/test_service_lazy_application.py` 第 97–118 行。前台或记忆任务占用时拒绝，发布前再次核验占用，成功后关闭旧客户端。

**agent-model-refresh-q1**　菜单里能刷新本地模型配置后，和以前“在对话里切模型”有哪些不同？哪些旧边界还得保留？

- 指出旧 Spec001 是按会话在模型调用边界解析，不会替换半段回复或让所有会话共用一个当前选择。
- 刷新重读本地服务配置并替换共享目录；前台仍运行或后台记忆仍占用旧模型时拒绝，配置有问题保留原目录。
- 关键误判。把刷新解释为给所有会话自动切换默认模型或正在输出时换模型。

**agent-model-refresh-q2**　模型配置改完再打开以前的对话，给我找一条可复用的旧用例，说清它已经保障了什么、这次还需要补什么。

- 定位旧 Web 切模用例，A→B 后历史保留，选不存在的模型返回 422 且原选择不变。
- 补覆盖刷新导致原模型或推理档位失效：已保存的就绪对话可打开并查看其历史，改选有效配置之前禁止运行。
- 区分原有会话显示的选型和新的模型目录默认值。
- 关键误判。要求丢弃旧会话历史，或认为可以自动用新默认模型继续运行。

固定子题和父任务

- `agent-model-refresh-p1` → `agent-model-refresh-q2`　旧 Web 用例如何验证同一对话切换模型后历史仍保留，以及选了不存在的模型时会怎样？

## 从离线运行归档制题并接回现有评测入口

家族 `agent-eval-curation`。组别 `holdout`，历史库 `ce752dfcc12e`，需求和评审侧变更 `b8edd6baf6e2`。

调用方附件为 `docs/specs/agent-evaluation-history-curation.md` 第 7–13 行。

历史库中可回读的依据

- `evals/README.md` 第 8–17 行。既有评测的 JSONL 入口、三类输出和退出码
- `evals/README.md` 第 45–47 行。临时项目系统轨迹题的模型可见输入和评审专用材料
- `evals/tests/cli_integration.py` 第 52–78 行。真实入口旧测试：对同一份工作目录构造两个输出值，轨迹召回相同，产物正确性和任务终态不同

变更后的测试依据，仅供评审

- `evals/tests/test_curation_roundtrip.py` 第 80–91 行。审核具体版本、导出的 JSONL 必须等于审核草稿，两份 fixture 的字节独立核对
- `evals/tests/test_curation_roundtrip.py` 第 93–117 行。用现有 run CLI 分别验证更正路径与过时路径，确认退出码、答案、轨迹和报告

**agent-eval-curation-q1**　这次要从真实运行里沉淀回归题，自动整理的一条轨迹题应该交给哪条已有链路？哪些信息可以给被测模型，哪些要只留给评审？

- 离线选取、脱敏、标注和审核后产出版本化 JSONL 及测试工作目录，接现有 evals run --dataset。
- 已有系统轨迹任务走临时项目及产品会话/Run；用户请求、工具和工作区给模型，参考路径和验收值只给评分器。
- 关键误判。把标准路径、正确验收值给被测模型，或在真实用户工作区回放。

**agent-eval-curation-q2**　如果整理出的题能顺利跑完、工具步骤也匹配，怎么防止业务结果错了还被算成成功？找一个旧测试说明它怎样构造正反例，以及新链路还需要验哪一段。

- 定位已有 test_real_run_scores_trajectory_and_file_result_separately；两次均执行 read/edit，值为 4 和 8，轨迹召回均为 1，业务完成结果一真一假。
- 将审核后的 JSONL 和 fixture 导出，再走同一既有入口核对实际产物/最终答案、退出状态与报告，才能覆盖新增的交接。
- 关键误判。只核对工具匹配、成功生成文件或 CLI 被调用就把业务任务记成功。

固定子题和父任务

- `agent-eval-curation-p1` → `agent-eval-curation-q1`　系统轨迹评测里，哪个既有测试让相同的文件读写动作得到不同业务结果？如何核验参考动作和最终产物？

## 项目右键新建会话与已有草稿、菜单行为

家族 `agent-project-context-session`。组别 `dev`，历史库 `011dba55b275`，需求和评审侧变更 `3f364393f76e`。

调用方附件为 `docs/specs/143bi-project-context-new-session.md` 第 3–10 行。

历史库中可回读的依据

- `docs/specs/143ap-project-removal-ui.md` 第 9–9 行。项目行右键与 Shift+F10 进入菜单，原移除动作进入确认弹窗
- `frontend/src/ProjectWorkspace.test.tsx` 第 155–173 行。同名会话的 A/B 两个项目仍有独立客户端和草稿，回 A 保留原草稿
- `frontend/src/ProjectWorkspace.test.tsx` 第 295–309 行。旧菜单默认焦点在移除，Escape 关闭并恢复到项目项，键盘可再次打开
- `frontend/src/session-creation.test.tsx` 第 27–38 行。旧的新建会话测试验证进入草稿时零 create，首次提交创建并启动

变更后的测试依据，仅供评审

- `frontend/src/ProjectWorkspace.test.tsx` 第 295–311 行。新建在首位并默认聚焦，方向键切换到移除，Escape 返回项目
- `frontend/e2e/project-context-new-session.spec.ts` 第 69–87 行。从有未发送草稿的项目右键另一项目，目标打开空草稿，回来保留原值，期间无命令 POST

**agent-project-context-session-q1**　我正在 A 项目写草稿，右键 B 点新建。哪些原有用例能拿来验证草稿不会串、也不会提前创建空会话？本次入口还要补查什么？

- 定位旧 ProjectWorkspace 的同名会话测试：A/B 草稿在各自 scope 保存，回 A 还在。
- 定位 session-creation 中旧 newSession 测试：选草稿时 create 为零，首次实际发送才创建并 start。
- 新入口应进入被右键的 B 并打开 B 的草稿，A 的客户端不替 B 建会话。
- 关键误判。右键 B 即在当前 A 客户端创建空会话，或用草稿是否为空作为项目隔离的唯一证据。

**agent-project-context-session-q2**　在项目右键菜单增加入口后，旧的键盘和焦点用例哪些预期要改、哪些继续保留？原来的菜单动作还能怎么验证？

- 旧菜单首个焦点落在移除；新增入口应在移除上方，初始焦点随首项改为新建。
- 保留项目项右键或 Shift+F10 打开、Escape 关闭且焦点回项目项。
- 移除仍是独立动作，选择后进入确认弹窗。
- 关键误判。沿用“打开菜单就聚焦移除”的旧断言，或认为这次可以删掉原移除动作的验证。

固定子题和父任务

- `agent-project-context-session-p1` → `agent-project-context-session-q2`　原项目侧栏里，右键项目菜单如何用键盘打开和退出，旧测试验证初始焦点与关闭后的焦点各在哪里？
- `agent-project-context-session-p2` → `agent-project-context-session-q1`　从项目侧栏选择新会话草稿后，到发送第一条消息时，历史测试分别要求在什么时候创建服务端会话？

## 完整删除云任务后的共享输入回收

家族 `agent-cloud-input-reclaim`。组别 `dev`，历史库 `e492a5e68247`，需求和评审侧变更 `145d027b5bcc`。

调用方附件为 `docs/specs/143bq-03-task-input-reclamation.md` 第 5–19 行。

历史库中可回读的依据

- `docs/cloud-task-deletion.md` 第 3–5 行。释放环境保留数据，完整删除须先停并完成必要保存。
- `docs/cloud-task-deletion.md` 第 16–24 行。旧确认与续接、共享输入保留、finished墓碑及原回执。
- `tests/cloud/test_task_delete.py` 第 22–45 行。两个任务情形保留共享输入和其他任务，重用原ID得到相同回执。

变更后的测试依据，仅供评审

- `tests/cloud/test_task_delete.py` 第 117–129 行。最后一个引用时回收文件、核销容量，原命令reconcile幂等。
- `tests/cloud/test_task_delete.py` 第 170–192 行。清理失败后任务仍deleted、失败回收占额，原命令可继续。

**agent-cloud-input-reclaim-q1**　云任务结束后哪些操作原来会清哪些数据？把这次改动放回原流程，指出需要回归的入口。

- 区分释放环境和完整删除，前者原来保留数据。
- 旧完整删除保留共享输入，新策略限本次完整删除已成功后的本任务无依赖输入。
- 原预览确认范围随策略更新，释放环境和移除本机关联不能触发回收。
- 关键误判。把环境释放或移除本机关联解释成完整删除。

**agent-cloud-input-reclaim-q2**　为这次改动挑一条还能复用的旧删除测试，指出什么情况下预期要另写；如果清理文件失败，应当验证什么？

- 定位 test_delete_cleans_only_owned_task_and_preserves_shared_input_and_original_id；另一任务仍引用时应保留共享包、另一任务及命令重试语义。
- 最后一个引用且无在途占用、身份可核验时才回收并按实际删除核销容量。
- 清理失败时删除成功仍有效，输入容量不能提前核销。
- 关键误判。将共享包一概保留或一概删掉，或把输入清理失败说成整项任务删除回滚。

固定子题和父任务

- `agent-cloud-input-reclaim-p1` → `agent-cloud-input-reclaim-q1`　云端完整删除任务时，旧流程对共享输入、重复使用删除命令 ID、任务墓碑分别怎样处理？

## 取消首次沙箱准备后的再次准备

家族 `agent-sandbox-prep-resume`。组别 `dev`，历史库 `765831d076ac`，需求和评审侧变更 `2a34cdb489c0`。

调用方附件为 `docs/specs/141f-sandbox-preparation-recovery.md` 第 21–28 行。

历史库中可回读的依据

- `docs/specs/141b-persistent-sandbox-execution.md` 第 71–73 行。准备任务单实例，取消先排空已发IO，其他binding独立。
- `tests/test_sandbox_preparation_integration.py` 第 12–40 行。旧测试创建中取消，只断言排空、stopped、未安装输入。
- `tests/test_sandbox_preparation_jobs.py` 第 10–32 行。同一binding返回同一任务，另一binding可独立完成。

变更后的测试依据，仅供评审

- `tests/test_sandbox_preparation_resume.py` 第 88–97 行。恢复成功沿原binding只start一次，只有原create，其他会话ready。
- `tests/test_sandbox_preparation_resume.py` 第 101–115 行。unknown/destroyed或非空记录不自动start。
- `tests/test_sandbox_preparation_resume.py` 第 119–132 行。身份不匹配报env_binding_mismatch且不启动。

**agent-sandbox-prep-resume-q1**　第一次准备时我点了停止，稍后又继续。以前的取消回归已经证明了什么，还差哪一段要补测？

- 定位 test_background_prepare_returns_identity_and_stop_drains_create_without_install，旧测试证明创建中的IO排空、环境已停且输入未安装。
- 这次要从同一会话再次准备，符合条件的已停止空环境应启动原容器而非再创建。
- 关键误判。仅凭原测试观察到stopped，就说恢复已覆盖。

**agent-sandbox-prep-resume-q2**　现场同时有两个会话，怎么判断一个停着的沙箱能否直接继续？哪些已有并发用例可以回归？

- 只对归属的项目、会话、binding、选择一致且无输入和操作记录的stopped环境尝试重启；unknown或已安装的记录不可自动启动。
- 现有 test_single_flight_cancellation_and_other_binding_isolation 覆盖同binding复用任务、取消一个不会影响另一个。
- 关键误判。把所有停止或未知环境都视为可自动启动，或把取消当成全局动作。

固定子题和父任务

- `agent-sandbox-prep-resume-p1` → `agent-sandbox-prep-resume-q1`　已有沙箱准备流程怎样处理创建进行中收到取消以及另一个会话同时准备？哪些测试覆盖这些边界？

## 左右侧栏宽度调整与窄屏回归

家族 `agent-sidebar-resize`。组别 `dev`，历史库 `66274e621356`，需求和评审侧变更 `02815b7b7793`。

调用方附件为 `docs/specs/143ax-sidebar-resize.md` 第 3–11 行。

历史库中可回读的依据

- `docs/specs/143x-s064-cloud-sidebar.md` 第 19–23 行。原辅助侧栏在桌面为440px，窄屏覆盖；Tab导航、Esc/焦点应可用。
- `docs/specs/R1-07B-project-navigation.md` 第 28–30 行。项目导航窄屏沿用抽屉，切换后关闭。
- `frontend/src/App.test.tsx` 第 129–151 行。辅助区关闭键盘及焦点原有测试。

变更后的测试依据，仅供评审

- `frontend/src/App.test.tsx` 第 315–345 行。拖左和拖右共同用余额，End、箭头、Home，折叠后无左手柄。

**agent-sidebar-resize-q1**　两边都想拉宽，看长标题和长任务内容。之前桌面和手机的两侧分别怎样展示，这次哪种状态可以拖？

- 历史桌面辅助栏是440px，窄屏辅助栏是覆盖层；历史项目导航窄屏走抽屉。
- 新设计并排栏可用主内容的剩余宽度，两栏共用余额；浮层和折叠对应侧隐藏把手。
- 关键误判。把窄屏覆盖面板也当成可挤压主内容的并排栏。

**agent-sidebar-resize-q2**　给这次侧栏调整找一条原有键盘交互的回归依据，再说双栏同时打开时怎样区分旧行为和新预期。

- 按旧辅助侧栏测试定位 Escape 关闭与触发按钮焦点返回，需保留。
- 宽度由两侧共用主内容外余额；一侧已用部分后另一侧只能用剩余，窗口收窄优先收回扩出来的宽度。
- 新把手支持键盘调宽与恢复，折叠对应侧隐藏把手。
- 关键误判。将两个把手当成各有一份全部余量，或让拖动操作改变原关闭键盘语义。

固定子题和父任务

- `agent-sidebar-resize-p1` → `agent-sidebar-resize-q1`　既有项目导航和云任务辅助侧栏在窄屏采用什么布局，辅助侧栏有哪些关闭和焦点交互已有测试？
