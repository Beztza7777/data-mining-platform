# 首页文件上传与数据展示 — 设计规格

日期: 2026-06-08 | 状态: 已确认

---

## 1. 需求概述

在登录后的首页添加文件读取与展示功能。用户上传 CSV/Excel/JSON/TSV 文件后，在浏览器中以表格、图表、统计摘要等形式预览数据，并支持导出。

### 约束

- **存储**: 临时预览（session 级别），不持久化到数据库或磁盘
- **布局**: 上传优先 — 顶部欢迎区 + 居中上传区 + 数据展示区
- **技术栈**: Flask API + 原生 JS + Chart.js（方案 B）
- **文件限制**: 单次上传 ≤ 10MB，表格预览最多 50 行

---

## 2. 文件变更

| 文件 | 操作 | 用途 |
|------|------|------|
| `app.py` | 修改 | 新增 `/api/upload`、`/api/export` 端点；首页改为带上传区 |
| `templates/index.html` | 新建 | 登录后首页 — 上传区 + 工具栏 + 数据展示区 |
| `requirements.txt` | 新建 | 记录 Python 依赖 |

不涉及数据库变更。

---

## 3. API 设计

### `GET /`
- 已登录 → 渲染 `index.html`（上传工作台）
- 未登录 → 显示导航链接

### `POST /api/upload`
- 接收 `multipart/form-data`，字段名 `file`
- Flask 端用 `pandas` 解析（`read_csv` / `read_excel` / `read_json` / `read_csv(sep='\t')`）
- 全量数据存入 `session["data"]`（dict → JSON 序列化，上限 10MB）
- 返回 JSON:

```json
{
  "ok": true,
  "filename": "sales.csv",
  "columns": ["日期", "销售额", "类别"],
  "dtypes": ["object", "float64", "object"],
  "rows": [["...", 1200, "A"], ...],
  "total_rows": 100,
  "stats": { "销售额": {"min": 100, "max": 5000, "mean": 1200.5, "nulls": 0} },
  "preview_rows": 50
}
```

- `rows` 仅返回前 50 行
- `stats` 仅对 `int64`/`float64` 列计算

### `GET /api/export?format=csv|xlsx`
- 从 `session["data"]["all_rows"]` 重建 DataFrame
- 用 `to_csv(index=False)` 或 `to_excel(index=False)` 生成文件流
- 设置 `Content-Disposition: attachment` 触发下载

### 错误处理
- 未登录 → 302 `/login`
- 不支持的文件格式 → `{"ok": false, "error": "不支持的文件格式"}`
- 文件过大 → `{"ok": false, "error": "文件过大，上限 10MB"}`
- 解析失败 → `{"ok": false, "error": "文件解析失败: ..."}`

---

## 4. 前端设计

### 页面结构

```
┌──────────────────────────────────────────────┐
│ 导航栏: 📊 数据挖掘平台    欢迎, xxx | 退出  │
├──────────────────────────────────────────────┤
│                                              │
│  ┌─ 上传区 ──────────────────────────────┐   │
│  │  📁 拖拽文件到此处 或 点击选择         │   │
│  │  支持 CSV / Excel / JSON / TXT        │   │
│  │  [选择文件]  (未选择文件)              │   │
│  └────────────────────────────────────────┘   │
│                                              │
│  ┌─ 工具栏 (上传后显示) ─────────────────┐   │
│  │ [📋表格] [📊图表] [📈统计] [⬇导出▾]  │   │
│  └────────────────────────────────────────┘   │
│                                              │
│  ┌─ 数据展示区 ──────────────────────────┐   │
│  │  (表格/图表/统计 切换显示)             │   │
│  └────────────────────────────────────────┘   │
│                                              │
└──────────────────────────────────────────────┘
```

### 交互行为

- **上传**: 支持拖拽 + 点击选择。文件选择后自动 fetch 上传，成功后切到表格视图
- **表格**: 表头点击排序（升/降/无），搜索框实时过滤行。大文件只渲染前 50 行，底部显示 "显示前50行 / 共N行"
- **图表**: Chart.js `<canvas>` 渲染。默认柱状图，右上角切换折线图/饼图。数值列自动选为数据源
- **统计**: Bootstrap 卡片网格，每列一个卡片显示行数/缺失/唯一值等；数值列额外显示 min/max/mean
- **导出**: 下拉按钮，选择 CSV 或 Excel，触发 `/api/export?format=` 下载

### 技术选型

- **Chart.js 4.x** CDN: `https://cdn.jsdelivr.net/npm/chart.js`
- **Bootstrap 5.3** CDN: 与 login/register 保持一致
- **原生 JS**: 无框架依赖，单一 `<script>` 块内完成 DOM 操作

---

## 5. Python 依赖

```
flask
pymysql
pandas
openpyxl
```

`openpyxl` 是 pandas `read_excel` 的 .xlsx 引擎。

---

## 6. 其他建议（额外改进）

1. **密码哈希**: 当前密码明文存储，建议使用 `werkzeug.security.generate_password_hash` / `check_password_hash`
2. **CSRF 保护**: 表单提交无 CSRF token，建议使用 Flask-WTF 或手动添加
3. **SQL 注入防护**: 当前使用参数化查询已安全，但 `app.secret_key` 硬编码建议改为环境变量
4. **文件类型图标**: 上传区可显示识别到的文件类型图标
5. **暗色模式**: 后续可加主题切换
6. **多文件批量上传**: 支持一次选多个文件，逐个解析展示
