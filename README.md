# boundary-log (`bl`)

记录你的个人边界，追踪你守住了几次。

数据存储在本地 SQLite（`~/.boundary-log/data.db`），不联网。

## 安装

```bash
cd /Users/allen/Documents/MeAI/projects/boundary-log
pip install -e .
```

安装后 `bl` 命令即可全局使用。

## 命令一览

### `bl add` — 添加边界

```bash
bl add "不在晚上10点后回工作消息"
bl add "不替别人承担情绪" --tag relationship
bl add "每天留1小时给自己" --tag self
bl add "不在下班后处理非紧急需求" --tag work
```

可选 `--tag`：`work` / `relationship` / `self`

---

### `bl test` — 记录测试事件

```bash
bl test 1 --result held
bl test 1 --result cracked --note "对方催了三次，但我没回"
bl test 2 --result avoided --note "今天没遇到这个场景"
```

`--result` 三选一：
- `held` — 守住了
- `cracked` — 裂了
- `avoided` — 没遇到（不计入执行率分母）

---

### `bl log` — 查看所有边界

```bash
bl log
```

输出带颜色的表格：
- 🟢 绿色：执行率 ≥ 80%
- 🟡 黄色：执行率 50%–79%
- 🔴 红色：执行率 < 50%
- `—`：尚无 held/cracked 记录

---

### `bl show [id]` — 查看某条边界的详细时间线

```bash
bl show 1
```

列出所有测试记录，时间 + 结果图标 + 备注：
- ✅ held
- 💥 cracked
- 🫥 avoided

---

### `bl stats` — 整体统计面板

```bash
bl stats
```

显示：
- 总边界数、总测试次数
- 整体执行率
- 最难守住的边界 TOP 3（cracked 最多）
- 最近 7 天活跃度

---

### `bl delete [id]` — 删除边界

```bash
bl delete 3
```

会显示确认提示，同时删除该边界下所有测试记录。

---

## 数据位置

```
~/.boundary-log/data.db
```

两张表：
- `boundaries`：id, content, tag, created_at
- `events`：id, boundary_id, result, note, created_at
