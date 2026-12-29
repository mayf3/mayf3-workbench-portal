# 同版交接核对 · Offline handoff receipts

用一个虚构的编辑部试试这个问题。编辑批准的稿件，发布台实际接手的稿件，以及编辑后来查看的稿件，是同一版吗？

首次使用时，在仓库根目录初始化演示目录。已有演示目录可跳过第一条命令。

```sh
python3 portal.py init --demo
python3 portal.py verify examples/receipt.json
```

示例以 [demo.json](../examples/demo.json) 中的 `draft → publish-demo` 为准。获得 `verified` 表示登记关系、三条记录和 [本地文件](../examples/sample.txt) 的内容摘要一致。所有结果都保留 `businessAccepted: false`。命令只读，不发布、不代人批准。

## 怎样读取结果

| status | 含义 | 下一步 |
|---|---|---|
| `verified` | 同一请求、版次和文件摘要可相互核对 | 如需业务签收，回到原系统核对身份与实际结果 |
| `pending` | 还在等下一条记录，缺文件、缺权限或当前平台不支持 | 查看 `reason`，按原请求核实 |
| `mismatch` | 登记关系、事件顺序、字段或文件不符 | 核对原始记录，保留有差异的版本 |

## 接入自己的工作台

参考 [receipt.json](../examples/receipt.json)。在私有目录单独保存回执与交付件。不要提交真实记录。

- `schemaVersion` 固定为 `handoff-receipt-v1`。字段名和数量与示例保持一致，不允许重复键或多余字段。
- `from` 和 `to` 是已登记的两个不同工作台 ID。`from` 的 `handoffs` 必须已经列出同一 `to` 和 `artifact`。示例的交付物名称是 `approved-copy`。
- `request` 是同一个请求编号，`revision` 是从 1 开始的整数。`sha256` 是交付文件原始字节的 SHA-256，以 64 个小写十六进制字符表示。三者须在每条事件中与顶层记录相同。
- `events` 按顺序记录本人批准、接收台接手、来源台回读。每条记录的 `id` 唯一，第二条起用 `after` 引用前一条的 `id`。尚未发生的步骤留空，例如只有批准记录时，数组只保留第一条。

| 顺序 | kind | by |
|---|---|---|
| 本人批准 | `approved` | `owner` |
| 接收台接手 | `picked_up` | 与 `to` 相同 |
| 来源台回读 | `read_back` | 与 `from` 相同 |

## 文件与信任边界

支持 macOS 和 Linux。回执为 UTF-8 JSON，最大 64 KiB。交付件为非空普通文件，最大 4 MiB。`file` 只填同目录文件名，限 1–128 个英文字母、数字、点、短横线或下划线，首字符为字母或数字。路径不得穿过符号链接或使用 `..`。完整事件匹配后才读取交付件。

**Scope.** The verifier compares local bytes, event references and one registered handoff. It cannot authenticate the author of a record, prove a delivery occurred, or grant business approval. A complete example can be written by one person. Confirm real outcomes with the systems that recorded them.
