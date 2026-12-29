# 从查重到 Hybrid 登记 · Hybrid walkthrough

[Hybrid 工作台基座](https://github.com/mayf3/mayf3-hybrid-workbench)提供工作台生成器。门户负责决定何时调用它、把项目关联到使用者的目录，并回读登记结果。两者也都可以单独使用。

在门户仓库根目录运行。先安装 Git、Python 3.10+ 和 [基座支持的 Node.js](https://github.com/mayf3/mayf3-hybrid-workbench/blob/f7eef57380ec4bf549fca6a07be3abc7ba15657c/package.json)，推荐 Node 24.11+ 的 24.x 版本。只需基座源码，不需要安装前端依赖。下方创建独立演示目录，已有目录可跳过初始化。

```sh
git clone https://github.com/mayf3/mayf3-hybrid-workbench.git ../mayf3-hybrid-workbench
git -C ../mayf3-hybrid-workbench checkout --detach f7eef57380ec4bf549fca6a07be3abc7ba15657c
W="$HOME/field-notes-hybrid-demo"
python3 portal.py --workspace "$W" init --demo
python3 portal.py --workspace "$W" find "插画"
python3 portal.py --workspace "$W" plan examples/hybrid.json
```

检查 `status`、`action` 和候选。只有 `compare` 配合 `create` 且确有独立交付物时才继续。粘贴当前 `review` 的值，勿带双引号。

```sh
python3 portal.py --workspace "$W" create examples/hybrid.json \
  --hybrid ../mayf3-hybrid-workbench \
  --review 'REPLACE_WITH_REVIEW' \
  --why 'The illustrator delivers versioned artwork independently of the manuscript.'
python3 portal.py --workspace "$W" show illustrate
python3 portal.py --workspace "$W" audit
python3 portal.py --workspace "$W" plan examples/hybrid.json
python3 portal.py --workspace "$W" serve --port 0
```

- 初次成功时 `readback` 为 `true`、`kind` 为 `hybrid`。打开命令输出的网址，目录里能找到 `Illustration`。再次预检返回 `reuse`。
- 在 `$W/boards/illustrate/` 检查 `workbench.manifest.json` 和 `ui/workbench.spec.json`。它们记录项目身份和 UI 声明。部署运行时、授予角色权限、接入业务数据和验收各有独立流程。
- [示例请求](../examples/hybrid.json)中的 `spec.businessKey` 与 `board.id` 一致，`spec.title` 与 `board.name` 一致。请按实际来源填写 `provenance`，不要把示例身份用于正式业务。
- 适配器核对上面版本中两个生成器模块的摘要，在临时目录调用官方 CLI。不同版本若模块字节不同会被拒绝。生成期间不连接网络，不改基座目录，不共享其状态。只使用可信的 Node 和代码副本。
- 遇到中断，先 `show illustrate` 和 `audit`。如果只留下了项目目录，按[补登记流程](catalog.md)使用去掉 `spec` 的申请。不要重复生成。

## English

Run the first block from the portal checkout with Git, Python 3.10+ and Node 24.11+ on the 24.x line. For an existing workspace, choose its path for `W` and skip `init`. Inspect the plan before replacing `REPLACE_WITH_REVIEW` in the second block. Only proceed for an authorized, independent output with status `compare` and action `create`.

The adapter checks the two generator modules against the pinned revision, runs the upstream CLI offline in a temporary directory, validates its manifest, registers the workbench and reads it back. Look under `$W/boards/illustrate/` for the manifest and `ui/workbench.spec.json`. Expect five boards and six uniquely owned responsibilities in the demo. The next plan returns `reuse`. This creates a project definition. You still control hosting, permissions, business data and acceptance.
