# 文件上传与数据展示 — 实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在登录后的首页添加文件上传（CSV/Excel/JSON/TSV）和数据展示（表格/图表/统计/导出）功能。

**Architecture:** Flask 后端提供 `/api/upload` 和 `/api/export` 两个 JSON API 端点，pandas 解析文件数据存入 session。前端用原生 JS + Chart.js 渲染交互式表格、图表和统计面板，Bootstrap 5 统一样式。

**Tech Stack:** Flask, pandas, openpyxl, Chart.js 4.x CDN, Bootstrap 5.3 CDN, 原生 JavaScript

---

## 文件清单

| 文件 | 操作 | 职责 |
|------|------|------|
| `app.py` | 修改 | 新增 upload/export API，首页渲染 index.html |
| `templates/index.html` | 新建 | 上传工作台：上传区 + 工具栏 + 数据展示区 |
| `requirements.txt` | 新建 | Python 依赖记录 |

---

### Task 1: 创建 requirements.txt

**Files:**
- Create: `requirements.txt`

- [ ] **Step 1: 写入依赖文件**

```txt
flask
pymysql
pandas
openpyxl
```

- [ ] **Step 2: 安装依赖**

Run: `pip install pandas openpyxl`
Expected: 成功安装，`pip show pandas openpyxl` 显示版本信息

- [ ] **Step 3: 提交**

```bash
git add requirements.txt
git commit -m "build: add requirements.txt with pandas and openpyxl"
```

---

### Task 2: 修改 app.py — 导入与常量 + 首页路由更新

**Files:**
- Modify: `app.py`

- [ ] **Step 1: 在 app.py 顶部添加 import**

在 `import pymysql` 之后添加以下导入：

```python
import pandas as pd
import io
import json
```

文件的第 1-3 行变为：

```python
from flask import Flask, render_template, request, session, redirect
import pymysql
import pandas as pd
import io
import json
```

- [ ] **Step 2: 在 `app.secret_key` 之后添加常量**

在 `app.secret_key = "exam_secret_key_2024"` 之后添加：

```python
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB
ALLOWED_EXTENSIONS = {"csv", "xls", "xlsx", "json", "txt", "tsv"}
```

- [ ] **Step 3: 修改 `/` 路由，已登录时渲染 index.html**

将现有 `index()` 函数中的登录分支改为渲染模板：

找到原来的：

```python
@app.route("/")
def index():
    if "username" in session:
        return f"""
        <h1>首页</h1>
        <p>欢迎, {session['username']}!</p>
        <a href="/logout">退出登录</a>
        """
    return """
    <h1>首页</h1>
    <a href="/login">登录</a> | <a href="/register">注册</a>
    """
```

替换为：

```python
@app.route("/")
def index():
    if "username" in session:
        return render_template("index.html", username=session["username"])
    return """
    <h1>首页</h1>
    <a href="/login">登录</a> | <a href="/register">注册</a>
    """
```

- [ ] **Step 4: 检查语法**

Run: `python -c "from app import app; print('OK')"`
Expected: 输出 `OK`（注意：这会触发 MySQL 连接，如果 MySQL 未启动会报 pymysql 错误，可忽略，只要没有 SyntaxError 即可）

- [ ] **Step 5: 提交**

```bash
git add app.py
git commit -m "feat: add imports, constants, and update index route for file upload"
```

---

### Task 3: 添加文件解析辅助函数

**Files:**
- Modify: `app.py`

- [ ] **Step 1: 在 `get_db()` 函数之后添加 `parse_file()` 函数**

在 `get_db()` 函数的 `return` 语句之后、`@app.route("/")` 之前，插入以下代码：

```python
def parse_file(file_stream, filename):
    """根据文件扩展名用 pandas 解析文件，返回 (ok, data_or_error)"""
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""

    if ext not in ALLOWED_EXTENSIONS:
        return False, "不支持的文件格式，支持: csv, xls, xlsx, json, txt, tsv"

    try:
        if ext == "csv":
            df = pd.read_csv(file_stream)
        elif ext in ("xls", "xlsx"):
            df = pd.read_excel(file_stream)
        elif ext == "json":
            df = pd.read_json(file_stream)
        elif ext in ("txt", "tsv"):
            df = pd.read_csv(file_stream, sep="\t")
        else:
            return False, "不支持的文件格式"
    except Exception as e:
        return False, f"文件解析失败: {str(e)}"

    # 将 Timestamp 等非 JSON 类型转换为字符串
    for col in df.columns:
        if df[col].dtype == "datetime64[ns]":
            df[col] = df[col].astype(str)
        elif df[col].dtype == "object":
            df[col] = df[col].where(df[col].notna(), None)

    columns = df.columns.tolist()
    dtypes = [str(dt) for dt in df.dtypes.tolist()]

    # 将 NaN 替换为 None（null in JSON）
    df = df.where(df.notna(), None)

    all_rows = df.values.tolist()
    total_rows = len(all_rows)
    preview_rows = min(total_rows, 50)

    # 计算数值列统计
    numeric_cols = df.select_dtypes(include=["int64", "float64"]).columns
    stats = {}
    for col in numeric_cols:
        col_data = df[col].dropna()
        if len(col_data) > 0:
            stats[str(col)] = {
                "min": round(float(col_data.min()), 2),
                "max": round(float(col_data.max()), 2),
                "mean": round(float(col_data.mean()), 2),
                "nulls": int(df[col].isna().sum()),
            }

    return True, {
        "filename": filename,
        "columns": columns,
        "dtypes": dtypes,
        "rows": all_rows[:preview_rows],
        "total_rows": total_rows,
        "stats": stats,
        "preview_rows": preview_rows,
    }
```

- [ ] **Step 2: 检查语法**

Run: `python -c "from app import app; print('OK')"`
Expected: 输出 `OK`

- [ ] **Step 3: 提交**

```bash
git add app.py
git commit -m "feat: add parse_file helper for CSV/Excel/JSON/TSV parsing"
```

---

### Task 4: 添加 /api/upload 端点

**Files:**
- Modify: `app.py`

- [ ] **Step 1: 在 `/logout` 路由之前添加 `/api/upload` 端点**

在 `@app.route("/logout")` 之前插入以下代码：

```python
@app.route("/api/upload", methods=["POST"])
def api_upload():
    if "username" not in session:
        return {"ok": False, "error": "请先登录"}, 401

    file = request.files.get("file")
    if not file or file.filename == "":
        return {"ok": False, "error": "未选择文件"}

    # 检查文件大小
    file.seek(0, 2)  # 移到文件末尾
    size = file.tell()
    file.seek(0)     # 回到开头
    if size > MAX_FILE_SIZE:
        return {"ok": False, "error": f"文件过大，上限 10MB，当前文件 {size / 1024 / 1024:.1f}MB"}

    ok, result = parse_file(file.stream, file.filename)
    if not ok:
        return {"ok": False, "error": result}

    # 全量数据存入 session
    session["data"] = {
        "columns": result["columns"],
        "dtypes": result["dtypes"],
        "all_rows": result["rows"],  # 注意：parse_file 已限制 50 行预览
        "total_rows": result["total_rows"],
        "filename": result["filename"],
    }

    result["ok"] = True
    return result
```

> **注意：** 如果 `parse_file` 只返回了 50 行预览行，那么 `session["data"]["all_rows"]` 也只存了 50 行。要支持导出全量数据，需要在 Task 5 之前修复：修改 `parse_file` 使其同时返回全量行，或者在 upload 端点中额外解析一次。这里在 upload 端点中额外解析一次全量数据。

- [ ] **Step 2: 改进 upload 端点以存储全量数据**

由于 `parse_file` 只返回前 50 行用于 API 响应，upload 端点需要额外存储全量数据到 session。修改上一步的代码，在 `ok, result = parse_file(...)` 之后添加全量数据存储逻辑：

```python
    # 重新读取全量数据存入 session（parse_file 只返回前50行视图）
    try:
        ext = file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
        file.stream.seek(0)
        if ext == "csv":
            df_all = pd.read_csv(file.stream)
        elif ext in ("xls", "xlsx"):
            df_all = pd.read_excel(file.stream)
        elif ext == "json":
            df_all = pd.read_json(file.stream)
        else:
            df_all = pd.read_csv(file.stream, sep="\t")

        # 处理 datetime 和 NaN
        for col in df_all.columns:
            if df_all[col].dtype == "datetime64[ns]":
                df_all[col] = df_all[col].astype(str)
            elif df_all[col].dtype == "object":
                df_all[col] = df_all[col].where(df_all[col].notna(), None)
        df_all = df_all.where(df_all.notna(), None)

        session["data"] = {
            "columns": result["columns"],
            "dtypes": result["dtypes"],
            "all_rows": df_all.values.tolist(),
            "total_rows": result["total_rows"],
            "filename": result["filename"],
        }
    except Exception:
        return {"ok": False, "error": "文件写入缓存失败"}

    result["ok"] = True
    return result
```

- [ ] **Step 3: 检查语法并测试端点逻辑**

Run: `python -c "from app import app; print('OK')"`
Expected: 输出 `OK`

- [ ] **Step 4: 提交**

```bash
git add app.py
git commit -m "feat: add /api/upload endpoint with session storage"
```

---

### Task 5: 添加 /api/export 端点

**Files:**
- Modify: `app.py`

- [ ] **Step 1: 在 `/logout` 路由之前添加 `/api/export` 端点**

在 `@app.route("/logout")` 之前插入以下代码：

```python
@app.route("/api/export")
def api_export():
    if "username" not in session:
        return redirect("/login")

    data = session.get("data")
    if not data:
        return {"ok": False, "error": "无数据可导出"}, 400

    fmt = request.args.get("format", "csv").lower()
    df = pd.DataFrame(data["all_rows"], columns=data["columns"])

    buf = io.BytesIO() if fmt == "xlsx" else io.StringIO()
    filename = data.get("filename", "data")

    if fmt == "xlsx":
        df.to_excel(buf, index=False, engine="openpyxl")
        buf.seek(0)
        return send_file(
            buf,
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            as_attachment=True,
            download_name=f"{filename.rsplit('.', 1)[0]}.xlsx",
        )
    else:
        csv_data = df.to_csv(index=False)
        buf.write(csv_data)
        buf.seek(0)
        return send_file(
            io.BytesIO(buf.getvalue().encode("utf-8")),
            mimetype="text/csv",
            as_attachment=True,
            download_name=f"{filename.rsplit('.', 1)[0]}.csv",
        )
```

- [ ] **Step 2: 在顶部导入中添加 `send_file`**

修改第一行：

```python
from flask import Flask, render_template, request, session, redirect, send_file
```

- [ ] **Step 3: 检查语法**

Run: `python -c "from app import app; print('OK')"`
Expected: 输出 `OK`

- [ ] **Step 4: 提交**

```bash
git add app.py
git commit -m "feat: add /api/export endpoint for CSV and Excel download"
```

---

### Task 6: 创建 templates/index.html — 完整前端页面

**Files:**
- Create: `templates/index.html`

- [ ] **Step 1: 创建完整的 HTML 模板**

写入文件 `templates/index.html`，完整内容如下：

```html
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <title>数据挖掘平台 - 首页</title>
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.7/dist/css/bootstrap.min.css" rel="stylesheet">
    <script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.7/dist/chart.umd.min.js"></script>
    <style>
        .upload-zone {
            border: 2px dashed #dee2e6;
            border-radius: 12px;
            padding: 48px 24px;
            text-align: center;
            cursor: pointer;
            transition: all 0.2s;
            background: #f8f9fa;
        }
        .upload-zone:hover, .upload-zone.dragover {
            border-color: #0d6efd;
            background: #f0f7ff;
        }
        .upload-zone .icon { font-size: 48px; color: #6c757d; margin-bottom: 12px; }
        .upload-zone .icon .material-symbols { font-size: 48px; }
        .toolbar { display: none; margin-bottom: 16px; }
        .toolbar.show { display: flex; }
        .sort-asc::after { content: " ▲"; }
        .sort-desc::after { content: " ▼"; }
        #table-container { overflow-x: auto; }
        #chart-container { display: none; }
        #stats-container { display: none; }
        .view-toggle .btn { margin-right: 4px; }
        .stat-card { text-align: center; }
        .stat-card .value { font-size: 24px; font-weight: 700; color: #0d6efd; }
        .stat-card .label { font-size: 13px; color: #6c757d; text-transform: none; }
    </style>
</head>
<body>
<nav class="navbar navbar-expand-lg navbar-dark bg-dark">
    <div class="container">
        <a class="navbar-brand" href="/">📊 数据挖掘平台</a>
        <div class="navbar-nav ms-auto">
            <span class="nav-link text-light">欢迎, {{ username }}</span>
            <a class="nav-link" href="/logout">退出</a>
        </div>
    </div>
</nav>

<div class="container mt-4">
    <!-- 上传区 -->
    <div class="upload-zone" id="upload-zone">
        <div class="icon">📁</div>
        <h5>拖拽文件到此处 或 点击选择</h5>
        <p class="text-muted mb-2">支持 CSV / Excel (.xlsx, .xls) / JSON / TXT / TSV</p>
        <input type="file" id="file-input" accept=".csv,.xls,.xlsx,.json,.txt,.tsv" hidden>
        <button class="btn btn-primary" id="select-btn">选择文件</button>
        <span class="text-muted ms-2" id="file-name">未选择文件</span>
    </div>

    <!-- 加载指示器 -->
    <div id="loading" class="text-center mt-3" style="display:none;">
        <div class="spinner-border text-primary" role="status">
            <span class="visually-hidden">加载中...</span>
        </div>
        <p class="text-muted mt-2">正在解析文件...</p>
    </div>

    <!-- 错误提示 -->
    <div id="error-msg" class="alert alert-danger mt-3" style="display:none;"></div>

    <!-- 工具栏 -->
    <div class="toolbar" id="toolbar">
        <div class="btn-group view-toggle me-auto" role="group">
            <button class="btn btn-outline-primary active" data-view="table">📋 表格</button>
            <button class="btn btn-outline-primary" data-view="chart">📊 图表</button>
            <button class="btn btn-outline-primary" data-view="stats">📈 统计</button>
        </div>
        <div class="dropdown">
            <button class="btn btn-success dropdown-toggle" data-bs-toggle="dropdown">⬇ 导出</button>
            <ul class="dropdown-menu">
                <li><a class="dropdown-item" href="#" id="export-csv">导出 CSV</a></li>
                <li><a class="dropdown-item" href="#" id="export-xlsx">导出 Excel</a></li>
            </ul>
        </div>
        <span class="text-muted ms-3 align-self-center" id="file-info"></span>
    </div>

    <!-- 表格视图 -->
    <div id="table-container">
        <div class="d-flex mb-2">
            <input type="text" class="form-control form-control-sm w-auto ms-auto" id="table-search" placeholder="搜索...">
        </div>
        <table class="table table-striped table-hover table-sm" id="data-table">
            <thead></thead>
            <tbody></tbody>
        </table>
        <p class="text-muted text-end" id="table-info"></p>
    </div>

    <!-- 图表视图 -->
    <div id="chart-container">
        <div class="mb-2 text-end">
            <button class="btn btn-sm btn-outline-secondary chart-type active" data-chart="bar">柱状图</button>
            <button class="btn btn-sm btn-outline-secondary chart-type" data-chart="line">折线图</button>
            <button class="btn btn-sm btn-outline-secondary chart-type" data-chart="pie">饼图</button>
        </div>
        <div style="max-height: 500px;"><canvas id="chart-canvas"></canvas></div>
    </div>

    <!-- 统计视图 -->
    <div id="stats-container">
        <div class="row" id="stats-row"></div>
    </div>
</div>

<script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.7/dist/js/bootstrap.bundle.min.js"></script>
<script>
// ===== 全局状态 =====
let currentData = null;    // API 返回的完整数据
let currentView = "table"; // 当前视图
let sortState = {};        // 排序状态 {columnIndex: "asc"|"desc"|null}
let chartInstance = null;  // Chart.js 实例
let currentChartType = "bar";

// ===== 上传事件 =====
const uploadZone = document.getElementById("upload-zone");
const fileInput = document.getElementById("file-input");
const selectBtn = document.getElementById("select-btn");
const fileName = document.getElementById("file-name");

selectBtn.addEventListener("click", (e) => { e.stopPropagation(); fileInput.click(); });
uploadZone.addEventListener("click", () => fileInput.click());

uploadZone.addEventListener("dragover", (e) => { e.preventDefault(); uploadZone.classList.add("dragover"); });
uploadZone.addEventListener("dragleave", () => uploadZone.classList.remove("dragover"));
uploadZone.addEventListener("drop", (e) => {
    e.preventDefault();
    uploadZone.classList.remove("dragover");
    if (e.dataTransfer.files.length > 0) handleFile(e.dataTransfer.files[0]);
});
fileInput.addEventListener("change", () => {
    if (fileInput.files.length > 0) handleFile(fileInput.files[0]);
});

async function handleFile(file) {
    fileName.textContent = file.name;
    document.getElementById("error-msg").style.display = "none";
    document.getElementById("loading").style.display = "block";

    const formData = new FormData();
    formData.append("file", file);

    try {
        const resp = await fetch("/api/upload", { method: "POST", body: formData });
        const data = await resp.json();
        document.getElementById("loading").style.display = "none";

        if (!data.ok) {
            showError(data.error);
            return;
        }
        currentData = data;
        document.getElementById("toolbar").classList.add("show");
        document.getElementById("file-info").textContent = `📄 ${data.filename} · ${data.total_rows} 行 · ${data.columns.length} 列`;
        switchView("table");
        renderTable();
        renderStats();
    } catch (err) {
        document.getElementById("loading").style.display = "none";
        showError("上传失败: " + err.message);
    }
}

function showError(msg) {
    const el = document.getElementById("error-msg");
    el.textContent = msg;
    el.style.display = "block";
}

// ===== 视图切换 =====
document.querySelectorAll(".view-toggle .btn").forEach(btn => {
    btn.addEventListener("click", function() {
        document.querySelectorAll(".view-toggle .btn").forEach(b => b.classList.remove("active"));
        this.classList.add("active");
        switchView(this.dataset.view);
    });
});

function switchView(view) {
    currentView = view;
    document.getElementById("table-container").style.display = view === "table" ? "block" : "none";
    document.getElementById("chart-container").style.display = view === "chart" ? "block" : "none";
    document.getElementById("stats-container").style.display = view === "stats" ? "block" : "none";
    if (view === "chart") renderChart();
    if (view === "stats") renderStats();
}

// ===== 表格渲染 =====
function renderTable() {
    if (!currentData) return;
    const { columns, rows } = currentData;
    const thead = document.querySelector("#data-table thead");
    const tbody = document.querySelector("#data-table tbody");

    thead.innerHTML = "<tr>" + columns.map((col, i) =>
        `<th data-col="${i}" style="cursor:pointer;">${col}</th>`
    ).join("") + "</tr>";

    tbody.innerHTML = rows.map(row =>
        "<tr>" + row.map(cell => `<td>${cell !== null && cell !== undefined ? cell : ""}</td>`).join("") + "</tr>"
    ).join("");

    document.getElementById("table-info").textContent =
        `显示前 ${rows.length} 行 / 共 ${currentData.total_rows} 行`;

    // 排序事件
    thead.querySelectorAll("th").forEach(th => {
        th.addEventListener("click", () => sortTable(parseInt(th.dataset.col)));
    });
}

function sortTable(colIndex) {
    const current = sortState[colIndex];
    const next = current === "asc" ? "desc" : current === "desc" ? null : "asc";
    sortState = {};
    sortState[colIndex] = next;

    // 更新表头样式
    document.querySelectorAll("#data-table thead th").forEach((th, i) => {
        th.classList.remove("sort-asc", "sort-desc");
        if (i === colIndex && next === "asc") th.classList.add("sort-asc");
        if (i === colIndex && next === "desc") th.classList.add("sort-desc");
    });

    if (!next) { renderTable(); return; }

    const sorted = [...currentData.rows].sort((a, b) => {
        const va = a[colIndex], vb = b[colIndex];
        if (va === null || va === undefined) return 1;
        if (vb === null || vb === undefined) return -1;
        if (typeof va === "number" && typeof vb === "number") return next === "asc" ? va - vb : vb - va;
        return next === "asc" ? String(va).localeCompare(String(vb)) : String(vb).localeCompare(String(va));
    });

    document.querySelector("#data-table tbody").innerHTML = sorted.map(row =>
        "<tr>" + row.map(cell => `<td>${cell !== null && cell !== undefined ? cell : ""}</td>`).join("") + "</tr>"
    ).join("");
}

// 表格搜索
document.getElementById("table-search").addEventListener("input", function() {
    const q = this.value.toLowerCase();
    document.querySelectorAll("#data-table tbody tr").forEach(tr => {
        tr.style.display = tr.textContent.toLowerCase().includes(q) ? "" : "none";
    });
});

// ===== 图表渲染 =====
document.querySelectorAll(".chart-type").forEach(btn => {
    btn.addEventListener("click", function() {
        document.querySelectorAll(".chart-type").forEach(b => b.classList.remove("active"));
        this.classList.add("active");
        currentChartType = this.dataset.chart;
        renderChart();
    });
});

function renderChart() {
    if (!currentData) return;
    const { columns, dtypes, rows } = currentData;

    // 找第一个数值列做 Y 轴，第一个非数值列做 X 轴
    const numIdx = dtypes.findIndex(d => d.includes("int") || d.includes("float"));
    const labelIdx = dtypes.findIndex(d => !d.includes("int") && !d.includes("float"));

    if (numIdx === -1) {
        document.getElementById("chart-canvas").parentElement.innerHTML =
            '<p class="text-center text-muted">没有数值列，无法生成图表</p>';
        return;
    }

    const labels = rows.map(r => r[labelIdx >= 0 ? labelIdx : 0]);
    const data = rows.map(r => r[numIdx]);

    const ctx = document.getElementById("chart-canvas").getContext("2d");
    if (chartInstance) chartInstance.destroy();

    chartInstance = new Chart(ctx, {
        type: currentChartType,
        data: {
            labels: labels,
            datasets: [{
                label: columns[numIdx],
                data: data,
                borderWidth: 2,
                backgroundColor: currentChartType === "pie"
                    ? labels.map((_, i) => `hsl(${i * 360 / labels.length}, 70%, 60%)`)
                    : "rgba(13, 110, 253, 0.5)",
                borderColor: "rgba(13, 110, 253, 1)",
            }]
        },
        options: {
            responsive: true,
            plugins: {
                legend: { display: currentChartType === "pie" },
            }
        }
    });
}

// ===== 统计渲染 =====
function renderStats() {
    if (!currentData || currentView !== "stats") return;

    const statsRow = document.getElementById("stats-row");
    let html = "";

    // 概览卡片
    html += `
    <div class="col-md-3 mb-3">
        <div class="card stat-card"><div class="card-body">
            <div class="value">${currentData.total_rows}</div>
            <div class="label">总行数</div>
        </div></div>
    </div>
    <div class="col-md-3 mb-3">
        <div class="card stat-card"><div class="card-body">
            <div class="value">${currentData.columns.length}</div>
            <div class="label">总列数</div>
        </div></div>
    </div>
    <div class="col-md-3 mb-3">
        <div class="card stat-card"><div class="card-body">
            <div class="value">${currentData.preview_rows}</div>
            <div class="label">预览行数</div>
        </div></div>
    </div>
    <div class="col-md-3 mb-3">
        <div class="card stat-card"><div class="card-body">
            <div class="value">${currentData.filename}</div>
            <div class="label">文件名</div>
        </div></div>
    </div>`;

    // 每列的统计
    const stats = currentData.stats || {};
    for (const [col, s] of Object.entries(stats)) {
        html += `
        <div class="col-md-3 mb-3">
            <div class="card stat-card"><div class="card-body">
                <div class="label">${col}</div>
                <div class="value">${s.mean}</div>
                <small class="text-muted">
                    min: ${s.min} / max: ${s.max} / 缺失: ${s.nulls}
                </small>
            </div></div>
        </div>`;
    }

    statsRow.innerHTML = html;
}

// ===== 导出 =====
document.getElementById("export-csv").addEventListener("click", () => exportFile("csv"));
document.getElementById("export-xlsx").addEventListener("click", () => exportFile("xlsx"));

function exportFile(format) {
    window.open(`/api/export?format=${format}`, "_blank");
}
</script>
</body>
</html>
```

- [ ] **Step 2: 提交**

```bash
git add templates/index.html
git commit -m "feat: create index.html with upload zone, table, chart, stats, and export"
```

---

### Task 7: 端到端验证

- [ ] **Step 1: 启动 Flask 应用**

```bash
python app.py
```

Expected: Flask 开发服务器在 `http://127.0.0.1:5000` 启动

- [ ] **Step 2: 手动验证登录流程**

1. 浏览器访问 `http://127.0.0.1:5000`
2. 注册一个测试账号
3. 登录后确认看到上传工作台界面
4. 上传一个 CSV 测试文件（可临时创建 `test.csv` 包含几行数据）
5. 确认表格视图、图表视图、统计视图正常切换
6. 测试导出 CSV 和 Excel

- [ ] **Step 3: 创建测试文件并验证**

```bash
echo "name,age,score
Alice,25,88
Bob,30,92
Charlie,28,76" > /tmp/test.csv
```

上传 `/tmp/test.csv`，确认:
- 表格显示 3 行数据
- 图表正确渲染柱状图
- 统计显示 age 和 score 的 min/max/mean

- [ ] **Step 4: 提交（如有修复）**

```bash
git add -A
git commit -m "fix: e2e validation fixes"
```

---

### Task 8: 最终提交

- [ ] **Step 1: 确认所有修改已提交**

```bash
git status
```

Expected: clean working tree

- [ ] **Step 2: 查看提交历史**

```bash
git log --oneline
```

Expected: 看到所有 task 的提交记录
