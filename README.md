# 接力 RelayDesk · 企业服务台

把表单或 CSV 里的请求分给处理组，找到对应的流程，生成待审单。人工批准后，后台进程写入交接清单并核对回执。复核人可以把一次改派留成案例，供维护者在发布新规则前重跑旧工单，检查哪些改对了、哪些又被分错了。

**[下载单文件演练](https://github.com/Louis119/relaydesk/releases/download/v1.0.0/relaydesk-walkthrough.html)**　·　[启动应用](#启动应用)　·　[配置模型 API](docs/模型接入.md)　·　[扩展业务](docs/二次开发.md)　·　[验收报告](docs/验收报告.md)

![重复推送误派给账务组。宽泛规则改错四条，更精确的匹配在首批 53 条上零退化。](docs/replay.svg)

这张单原先命中了账务组的“重复”。把所有带“重复”的工单都改派给技术组，会误伤“重复扣款”。更窄的条件通过了首轮测试。加入历史案例后，即使总分没变，系统仍能定位到 3 条被改错的工单。[查看具体反例和修复结果](docs/验收报告.md)

**技术栈**　Python · FastAPI · PostgreSQL 17 · Redis Streams · Docker Compose

- 两个业务进程与一个回放进程独立消费消息。支持延迟重试、租约回收、审批快照、回执核对和版本回滚。
- 附企业服务台、研发缺陷和教务服务三个业务包。默认用规则分流，个人模型建议与后台策略分开运行。
- [189 项测试](reports/tests.json) 和 [16 组回放对照](reports/delta.json) 均在隔离环境复跑。两名业务进程处理重复提交的 200 条合成请求，核验得到 [200 份不同回执](reports/recovery.json)。这些数字只描述随附实验。

## 启动应用

先看效果可以下载上方 HTML，在浏览器里打开，点「提交请求」。它包含可逐步查看的执行轨迹、架构图、故障实验和 Python 练习，只使用合成数据。源码包中也有同一份 [离线演练](docs/离线演练.html)。

完整应用需要 Python 3.9+、Docker 和 Compose v2。首次构建时需要联网，无需准备模型密钥。

```bash
git clone https://github.com/Louis119/relaydesk.git
cd relaydesk
python3 manage.py up --open
```

如果已下载 [源码压缩包](https://github.com/Louis119/relaydesk/releases/download/v1.0.0/relaydesk-source.zip)，解压后进入 `relaydesk` 目录，直接执行最后一行。国内下载较慢时，首次启动可改用 `python3 manage.py up --mirror --open`。端口被占用时可附加 `--port 19702`。首次生成的 `.env` 只留在本机，详见 [部署与复现](docs/部署与复现.md)。

| 启动后可用 | 可以做什么 |
| --- | --- |
| [请求队列](http://127.0.0.1:19701/#queue) | 从第一张待复核单开始，核对分组、流程和执行轨迹 |
| [模型 API](http://127.0.0.1:19701/#api) | 选择 DeepSeek 或通义千问，粘贴个人 API Key，点「测试连接」。测试只发固定短句，可能计费。可选在当前标签页临时使用 15 分钟 |
| [API 文档](http://127.0.0.1:19701/docs) | 试算一条请求，复制 cURL 或 Python，下载 OpenAPI。另见 [接口与权限](docs/接口与权限.md) |
| [运行监控](http://127.0.0.1:19701/#monitor) | 检查调度进程、两条队列、进程心跳和回执恢复记录 |

这些地址指向你启动的本机服务。个人模型只在明确发起试分时收到所选正文与处理组职责，建议可以带入复核单。后台进程不会用这把密钥执行批量回放。不要在 GitHub、工单、演练文件或聊天里填写密钥。

```bash
python3 manage.py status       # 查看服务
python3 manage.py verify       # 在独立的临时容器里运行测试与故障实验
python3 manage.py stop         # 停止工作台，保留本机数据
```

只想先读 Python 时，可以运行 `python3 practice/one_ticket.py`，再用 `python3 practice/start.py` 生成带自检的练习。

### 在演示空间完成第一轮

1. 选择「企业服务台」，点「带我走一轮 → 打开演示请求」。查看 `SD-4101` 的关键词和 `FIN-02` 流程。
2. 点「试着改派」，检查技术组的 `SRE-04` 步骤，保留「收录为回放案例」后批准。确认交接清单只有一份回执。
3. 点「用这次纠正做回放 → 同时回放 A 和 B」。两次比较使用相同的 53 条案例。A 将所有含“重复”的请求交技术组，改对 2 条、改错 4 条。B 要求同时出现“重复”和“推送”，改对 1 条、改错 0 条。核对 B 后可手动发布。
4. 在「回放评测 → 历史案例库」填入 24 条边界样例，预览并填写来源。确认导入后复查在用策略。两版同为 58/77，却有 3 条旧题退化。按反例收窄条件、替换第一条规则后再测，结果为 61/77。
5. 回到「版本记录」核对生效版本，或者切回更早版本。已批准的单据和回执保持不变。再次练习可用离线演练，避免重复修改工作空间。

要试自己的材料，切换到「我的空间」。使用 [多列表格示例](examples/service/request-export.csv) 练习批量送入请求，用 [已复核历史表](examples/service/archive-export.csv) 练习回放案例导入。前者会在确认后创建任务，后者只作为评测数据。只使用经过授权和脱敏的内容。

## 系统如何分工

![业务任务和回放走独立消息流，状态与回执统一保存在 PostgreSQL](docs/architecture.svg)

PostgreSQL 保存事实，Redis Streams 传递任务编号与投递代次。进程使用带时限的执行权，写入以交接编号去重，重试前先查回执。两类进程可以独立扩缩，模型只建议处理组。回放共享决策函数，无权执行交接。

| 实测问题 | 附带证据 |
| --- | --- |
| 写入成功后进程退出，能否避免再写一单 | [崩溃恢复与两进程重复提交](reports/recovery.json) |
| Redis 中断或回放进程离线，普通工单如何处理 | [临时 Compose 栈的中断实验](reports/outage.json) |
| 总分相同能否发现退化 | [逐案例规则实验](reports/strategy.json) 与 [本机模型对照](reports/model.json) |
| 换到第三个业务场景需要改多少核心代码 | [教务插件](extensions/training.py) 与 [端到端结果](reports/extension.json) |

### 从一个文件开始扩展

```bash
python3 manage.py scaffold --plugin partner
python3 manage.py verify --plugin partner
```

在 [扩展示例](extensions/training.py) 的基础上生成 `extensions/partner.py`，可以在里面更换来源字段、分组、流程文档、测试案例和回执工具。第二行在临时数据库中检查新插件是否能生成待审单。通过后按 [二次开发指南](docs/二次开发.md) 绑定业务空间和写入目标。

## 阅读路径

- [产品边界与角色](docs/产品与验收.md) · [从一张工单读代码](docs/从一张工单读代码.md)
- [调度、状态机与故障窗口](docs/架构与可靠性.md) · [接口与权限](docs/接口与权限.md)
- [二次开发](docs/二次开发.md) · [部署与复现](docs/部署与复现.md) · [验收报告与已知不足](docs/验收报告.md)

**适用边界**　这是能在单机容器中运行的应用起点。默认只监听本机，独立工作空间用于区分数据，默认用户拥有所有操作权限。示例交接写到本机数据库。真正接入企业系统前需另做身份体系、密钥管理、备份、容量及下游回执能力评估。所有数字都只描述附带样本与测试环境。
