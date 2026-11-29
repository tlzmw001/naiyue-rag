# EBT 新增六题

沿用 [v1 材料清单](../../v1/sources.md)锁定的 TRIAD 提交、文件指纹、25 份候选用例。每道题的 corpus_ref 都是 `ebt-test-cases`。调用方按 attachment_ref 的编号，从 requirements.csv 以标准 CSV 规则读取对应 id 的 text，原样作为带编号的需求附件。不要摄取需求附件、作者关联表或本评审文档。六道问题由制题者根据作者实际材料拟写，语义标签待复核。

本机六份附件在 `data/ebt-0073-attachments/`，原文可在任一有同版资料的机器按上述编号重建。与 v1 的 120 相同，使用 UTF-8，将标题 `# EBT-REQ-{id}`、两个 LF、CSV 的原始 text、一个 LF 依次写出。以下列出评审者需要逐题核对的对象与语义。

## ebt102-cases

Which existing test is linked to this trace restriction, and which side of the restriction does it actually exercise?

作者关联用例为 141。附件字节 SHA-256 为 `d4fcbb15756f6602909e22ad9b95cbbf77c9324e3894c5e4f566d0cb907e4d06`。

- 定位 141 Establish Trace。已注册订阅者在 UML 制品与需求之间建立跟踪，结束时两者已有这条跟踪。
- 需求 102 要求只有已注册订阅者能建立跟踪；141 的前置条件是已注册，这条用例没有执行未注册者的拒绝路径。
- 关键误判。把 141 说成已经验证了未注册订阅者被拒绝。

## ebt104-cases

What existing cases cover completing subscriber registration under a manager and leaving registration without one? Give the outcome of each.

作者关联用例为 143, 144。附件字节 SHA-256 为 `f6e9e27f622cc8d8fe351656f62cf823bc86db8888042c1302b333e48ee0737e`。

- 定位 143 和 144。143 从有效订阅者及至少一个有效管理器开始，登记完成后订阅者归该管理器。
- 144 中有效订阅者试图在尚未登记到管理器时退出注册，最终从系统中移除。
- 关键误判。把 144 的结果说成仅注册失败、订阅者仍作为有效成员留在系统里。

## ebt107-cases

Which regression case would you reuse for deleting a subscription, and what should the tester arrange and verify?

作者关联用例为 145。附件字节 SHA-256 为 `e3ed38bad5e165006e8061b91910489248efa9f2c35b9c1be1ddae270459064e`。

- 定位 145 Delete subscriptions。前置是系统里至少有一个已建立的订阅。
- 由用户删除该订阅，检查该订阅已经被删除。
- 关键误判。把要删除的对象写成订阅者、管理器或需求本身。

## ebt111-cases

For this notification requirement, which old cases should we keep, and how do their expected outcomes differ after the manager receives the message?

作者关联用例为 149, 150。附件字节 SHA-256 为 `311b8f8892edeee233e2c6018d7fc1b3afbf0e3c3e589c82a6832ee329881178`。

- 定位 149、150；两条都预置管理器已有注册订阅者，由相关管理器接收发给该订阅者的通知。
- 149 的非推测事件写本地事件日志；150 的推测事件按预先定义的协议处理。
- 关键误判。把两种通知都写成本地日志，或把两个预期说反。

## ebt116-cases

Find the existing case for speculative-event processing. What does it expect to happen to the model and to the reply, and what does it say about timing?

作者关联用例为 152。附件字节 SHA-256 为 `be049257498c736b54f183b694060be38f478febc3fa7fb0f69e5a3ae64de998`。

- 定位 152；推测查询已发给相关管理器，管理器解析消息确认类型，向性能模型注入值、重跑并汇总结果。
- 检查已返回响应，且模型恢复到先前状态。需求 116 使用 immediately，但该用例没有给出数值时限或计时断言。
- 关键误判。编造耗时阈值，或将临时注入的状态说成永久保留。

## ebt129-cases

Which test covers finding the audience of an incoming event, and what connects the event to the subscribers it should identify?

作者关联用例为 160。附件字节 SHA-256 为 `5152db29f43c4615c1b348ba912f8fc4db0b42cb4a3bd1aeb1e3e2c5f07d6f3b`。

- 定位 160 Event server identifies subscribers。事件服务器先收到事件消息，并从中识别受到影响的需求。
- 查找订阅这些受影响需求的订阅者，最终识别全部相关订阅者。
- 关键误判。把查找相关订阅者说成向所有订阅者广播，或声称该测试已经验证消息送达。
