# Workbench Portal · 工作台门户

[English](README.en.md) · [示例](examples/) · [Agent Skill](skills/workbench-portal/SKILL.md) · [接入 Hybrid](docs/hybrid.md) · [MIT](LICENSE)

在一个地方查清楚，**谁负责这件事、交付什么、交给谁、怎样验收**。人可以打开网页看，Agent 可以读同一份目录，在新增前查重，确认需要独立工作台后再生成、登记和回读。

![林间通信示例，展示四个工作台、五项职责和四条交接](docs/portal.png)

## 先试一遍

需要 macOS 或 Linux、Python 3.10+。基础功能只用标准库。可以[下载发行包](https://github.com/mayf3/mayf3-workbench-portal/releases/latest)解压，或使用 Git。

```sh
git clone https://github.com/mayf3/mayf3-workbench-portal.git
cd mayf3-workbench-portal
python3 portal.py --workspace ./workspace init --demo
python3 portal.py --workspace ./workspace serve
```

打开 [http://127.0.0.1:8765](http://127.0.0.1:8765)。按 `/` 搜“文章”，打开写作间，看看审定稿交给谁。点“职责”查看缺口和重叠。可切换中英文界面，工作台内容沿用原文。`Ctrl+C` 停止，端口占用可用 `serve --port 0` 自动分配。再次启动只运行最后一条。

## 试着提两个需求

在同一仓库目录另开终端。以下操作都基于虚构的《林间通信》示例。

```sh
export WORKBENCH_PORTAL_INDEX="$PWD/workspace/WORKBENCHES.md"
python3 portal.py find "文稿编辑"
python3 portal.py plan examples/reuse.json
python3 portal.py plan examples/new.json
```

1. **“再建一个写稿的台。”** 第一个计划返回 `reuse`，已登记的 `draft` 负责写作和编辑。若只缺一页视图，扩展写作间即可。
2. **“印前需要逐页核对出血和字体。”** 第二个计划返回 `compare`。看完 `alternatives` 和 `candidates`，确认需要单独交付校样记录后，将输出里的 `review` 值粘贴到下方。`blocked` 时先核实原因。

```sh
python3 portal.py create examples/new.json --review '替换为刚才的 review 值' --why '印前校样需要按页交付尺寸与字体核对记录'
python3 portal.py show proof
python3 portal.py audit
python3 portal.py plan examples/new.json
python3 portal.py verify examples/receipt.json
```

刷新网页应看到 5 个工作台和 6 项唯一归属的职责。再次规划会建议复用。最后一条核验的是**写作间到发行台**的同版交接示例。`verified` 只表明本地证据一致，业务结果由实际执行系统确认。[回执说明](docs/receipts.md)

## 用自己的数据

选择一个**新的空目录**。项目代码和个人数据可以放在不同位置。示例不会自动导入。

```sh
W="$HOME/my-workbenches"
python3 portal.py --workspace "$W" init
export WORKBENCH_PORTAL_INDEX="$W/WORKBENCHES.md"
python3 portal.py audit
python3 portal.py serve
```

- **第一台**可复制 [examples/reuse.json](examples/reuse.json) 到自己的目录改写。在空目录中它没有前置依赖。用上面的 `plan → create → show → audit` 流程登记。已有项目看[补登记与字段说明](docs/catalog.md)。
- **用 Hybrid 生成**可按[接入教程](docs/hybrid.md)指定基座源码。门户调用真实生成器，校验产物并自动登记。普通 `create` 只生成本地清单和说明。两种方式都不会启动业务服务。
- **连接 Agent**可直接把 [Skill](skills/workbench-portal/SKILL.md) 给 Agent 阅读。支持本地 Skills 的客户端也可在仓库根目录执行下方命令。工作区自带 `AGENTS.md` 和 `WORKBENCHES.md`，从其他项目调用时请明确提供该索引路径。
- **定期检查**可运行 `python3 portal.py audit --every 3600`，进程存活期间每小时复核一次。也可用自己的定时器调用单次 `audit`。未列入职责表的现实需求仍需人或 Agent 定期补充。

```sh
mkdir -p "$HOME/.agents/skills"
dest="$HOME/.agents/skills/workbench-portal"
if [ ! -e "$dest" ] && [ ! -L "$dest" ]; then ln -s "$PWD/skills/workbench-portal" "$dest"; fi
```

给 Agent 的示例任务

> 用 $workbench-portal 查一下谁负责文稿审定，把交付物、接手方、验收条件和可能重复的入口列给我。先只读检查。

## 运行边界

网页只监听本机回环地址，同机进程可读取目录。`/api/registry` 给出登记，`/api/portal` 增加职责矩阵、候选与检查结果。请勿将端口转发到公网。真实目录、回执、账号、密钥和内部链接留在私有工作区。仓库只提供虚构数据。门户不会主动扫描网络、替你批准、调度外部 Workflow 或推送数据到 GitHub。

[目录规则和恢复方法](docs/catalog.md) · [贡献与测试](CONTRIBUTING.md) · [MIT 协议](LICENSE) 适用于本仓库。外部基座按其仓库自己的许可说明使用。
