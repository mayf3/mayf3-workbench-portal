# 目录、检查与补登记

一个工作区拥有一份 `catalog.json`。CLI 优先使用明确指定的 `--workspace DIR`，其次是 `WORKBENCH_PORTAL_INDEX` 指向的现有 `WORKBENCHES.md` 的绝对路径，最后是当前目录下的 `workspace/`。显式索引无效会报错。`init` 仅接受空目录或尚未创建的目录。

## 怎么界定职责

请先独立列出团队必须完成的工作，再与现有分工核对。可在没有并发写入时备份并编辑私有 `catalog.json` 的 `name` 和 `required`。每项职责用稳定的 `对象.动作` 英文键表示，如 `story.edit`。把 `print.proof` 加进示例的 `required` 后运行 `audit`，会看到一项缺口。登记 [proof](../examples/new.json) 后这项缺口消失。

每个键的主责数为 0 是缺口，1 为唯一归属，大于 1 为重叠。新登记的职责自动加入 `required`。检查只覆盖这份声明与指定目录。两种措辞可能指向同一件事，目录之外的职责可能还没被提出。需要定期结合实际请求、遗漏的交接和返工情况复核。空目录的零缺口只说明还没有列出要求。

## 提交一份请求

参阅 [本地请求](../examples/new.json) 与 [Hybrid 请求](../examples/hybrid.json)。普通请求顶层只有 `board`，Hybrid 新建请求另有 `spec`。所有表内字段都要提供。字符串使用非空单行，最多 512 字符。`kind` 由登记流程填写。

| 字段 | 填写方法 |
| --- | --- |
| `id`、`name`、`aliases` | 稳定 ID，显示名称，别名数组。ID 用小写英文、数字及短横线，首位为英数，最长 64 位 |
| `primaryKey`、`alsoOwns` | 主责键和其他由它独立负责的键数组。协作者用交接表达 |
| `role`、`deliverable`、`boundary` | 做什么，交付什么，职责到哪里为止 |
| `acceptance` | 如何据实核对本次交付 |
| `entry` | 未上线时为 `null`，或填不带凭据的 HTTP(S) 链接。不要把秘密放在 URL 中 |
| `handoffs` | 每项给出已登记的 `to` 和 `artifact`。没有下游时用空数组 |

先 `find` 再 `show`。比较交付物、别名和上下游后执行 `plan`。名称归一化、主责键、交付物等命中会触发复用或冲突，近似搜索提供候选。`compare` 仍需判断是否扩展原台即可。`review` 绑定申请、当时的目录和清单，变化后需重新预检。它不能代替授权。`--why` 至少 10 个字符，请写清独立交付物。若需保留本次决定，妥善保存命令输出到私有目录。

## 补登记与恢复

`audit` 只检查 `boards/` 下一级非隐藏的项目目录，不跟随链接。已有工程可以保留原地，在工作区内用单独目录保存索引清单，并在 `entry` 指向已有服务。也可以使用已位于 `boards/<id>/` 下的真实项目。目录名必须与清单 ID 一致。保留原有文件，切勿覆盖现有清单。

1. 找到 `workbench.manifest.json`。支持 Hybrid 生成的 `workbench-project-manifest-v1`（核对 `businessKey`、`title` 和 `domainId`）和本地索引。没有清单的项目需先确认归属。下面是本地索引的完整示例，放在 `boards/proof/workbench.manifest.json`。
2. 准备只含 `board` 的申请，名称和 ID 必须与清单一致。先查重。即使是 Hybrid 补登记也移除顶层 `spec`。
3. 确认 `plan` 返回 `compare` 和 `adopt` 后再执行补登记。已有项目文件保持原样。多个已知候选可以逐个补收，未判定的目录会阻止新建。

```json
{"schemaVersion":"portal-local-v1","id":"proof","name":"校样室 · Proof"}
```

在有 `draft` 且尚未登记 `proof` 的演示工作区中，放入上述清单后可按以下步骤验证。

```sh
python3 portal.py audit
python3 portal.py plan examples/new.json
python3 portal.py adopt examples/new.json --review 'REPLACE_WITH_REVIEW' --why '已有独立的逐页校样记录，需要关联原来的交付项目'
python3 portal.py show proof
python3 portal.py audit
```

CLI 登记使用工作区文件锁、暂存目录和原子替换目录文件。请避免同时手工改文件。写入中断后先 `show` 原 ID，再 `audit`。若清单已落盘且尚未登记，走上述补登记流程。若目录不可读，先恢复有效文件。清单和目录文件各限 4 MiB。

## 自动检查

`audit`、`plan` 和 `verify` 按结果返回进程退出码。`0` 表示执行成功（`plan` 可能建议复用），`1` 表示待核实、阻塞或证据不符，`2` 表示输入或执行错误。`audit --every 3600` 持续输出多份 JSON，取值范围 10–86400 秒。单次检查适合接入定时器。

本机网页支持 `GET /api/portal` 和 `GET /api/registry`。两者读取本地目录，前者额外带 `coverage`。文件不可读时请处理错误，不能据此判定没有工作台。只有通过本工具的登记路径会执行预检。手工绕过、其他仓库或未读取 Skill 的 Agent 不受它强制约束。
