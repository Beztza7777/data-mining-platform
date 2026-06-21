# 深色科技风全站翻新 — 实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将全站 5 个页面统一为深色科技风（dark tech），CSS 变量驱动，移除 Bootstrap CSS，保留 Bootstrap JS。

**Architecture:** 纯 CSS 翻新，无后端逻辑变更。每个模板页面在 `<style>` 中定义 `:root` 变量，所有组件引用变量。`landing.html` 为新建文件，`index.html` CSS 重写量最大。

**Tech Stack:** Flask + Jinja2 模板，原生 CSS 变量，Chart.js（保留），Bootstrap JS only（保留 dropdown）

---

### Task 1: 新建着陆页模板

**Files:**
- Create: `templates/landing.html`

- [ ] **Step 1: 创建 landing.html 完整页面**

```html
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>数据挖掘平台 — 智能数据分析</title>
    <style>
        :root {
            --bg: #0f172a;
            --card: #1e293b;
            --border: #334155;
            --accent: #e94560;
            --accent-hover: #ff6b81;
            --text: #e2e8f0;
            --text2: #94a3b8;
            --text3: #64748b;
        }
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body {
            background: var(--bg);
            color: var(--text);
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
            min-height: 100vh;
            display: flex;
            flex-direction: column;
        }
        /* Navbar */
        .navbar {
            display: flex;
            align-items: center;
            justify-content: space-between;
            padding: 14px 32px;
            border-bottom: 1px solid var(--border);
            background: rgba(15, 23, 42, 0.95);
            backdrop-filter: blur(10px);
            position: sticky; top: 0; z-index: 100;
        }
        .navbar-brand { font-size: 18px; font-weight: 700; color: var(--accent); text-decoration: none; }
        .navbar-links { display: flex; gap: 16px; align-items: center; }
        .navbar-links a { color: var(--text2); text-decoration: none; font-size: 14px; transition: color 0.2s; }
        .navbar-links a:hover { color: var(--text); }
        .btn { display: inline-block; padding: 10px 24px; border-radius: 8px; font-size: 14px; font-weight: 600; text-decoration: none; cursor: pointer; border: none; transition: all 0.2s; }
        .btn-primary { background: var(--accent); color: #fff; }
        .btn-primary:hover { background: var(--accent-hover); transform: translateY(-1px); box-shadow: 0 4px 20px rgba(233,69,96,0.35); }
        .btn-outline { background: transparent; border: 1px solid var(--border); color: var(--text); }
        .btn-outline:hover { border-color: var(--text2); background: var(--card); }

        /* Hero */
        .hero {
            flex: 1;
            display: flex; flex-direction: column; align-items: center; justify-content: center;
            text-align: center; padding: 80px 24px 60px;
            max-width: 780px; margin: 0 auto;
        }
        .hero-icon { font-size: 64px; margin-bottom: 20px; }
        .hero h1 { font-size: 36px; font-weight: 800; color: var(--text); margin-bottom: 12px; letter-spacing: -0.5px; }
        .hero .tagline { font-size: 16px; color: var(--text2); margin-bottom: 32px; letter-spacing: 2px; }
        .hero .actions { display: flex; gap: 12px; margin-bottom: 48px; }

        /* Feature cards */
        .features {
            display: grid;
            grid-template-columns: repeat(3, 1fr);
            gap: 16px;
            width: 100%;
            max-width: 600px;
        }
        .feature-card {
            background: var(--card);
            border: 1px solid var(--border);
            border-radius: 12px;
            padding: 24px 16px;
            text-align: center;
            transition: border-color 0.2s;
        }
        .feature-card:hover { border-color: var(--accent); }
        .feature-card .num { font-size: 28px; font-weight: 800; color: var(--accent); margin-bottom: 4px; }
        .feature-card .label { font-size: 13px; color: var(--text3); }

        /* Footer link */
        .hero .footer-link { margin-top: 36px; font-size: 14px; color: var(--text3); }
        .hero .footer-link a { color: var(--accent); text-decoration: none; font-weight: 600; }
        .hero .footer-link a:hover { text-decoration: underline; }

        @media (max-width: 640px) {
            .hero h1 { font-size: 26px; }
            .features { grid-template-columns: 1fr; max-width: 280px; }
            .hero { padding: 40px 16px 40px; }
        }
    </style>
</head>
<body>
    <nav class="navbar">
        <a href="/" class="navbar-brand">📊 数据挖掘平台</a>
        <div class="navbar-links">
            <a href="/login">登录</a>
            <a href="/register" class="btn btn-primary">免费注册</a>
        </div>
    </nav>

    <section class="hero">
        <div class="hero-icon">📊</div>
        <h1>数据挖掘平台</h1>
        <p class="tagline">上传 · 分析 · 可视化 · 导出</p>
        <div class="actions">
            <a href="/register" class="btn btn-primary">立即开始</a>
            <a href="#features" class="btn btn-outline">了解更多 ↓</a>
        </div>

        <div class="features" id="features">
            <div class="feature-card">
                <div class="num">6</div>
                <div class="label">支持格式</div>
            </div>
            <div class="feature-card">
                <div class="num">5</div>
                <div class="label">图表类型</div>
            </div>
            <div class="feature-card">
                <div class="num">K-Means</div>
                <div class="label">算法分析</div>
            </div>
        </div>

        <p class="footer-link">
            已有账号？<a href="/login">立即登录 →</a>
        </p>
    </section>
</body>
</html>
```

- [ ] **Step 2: 验证** — 启动 Flask，访问 http://127.0.0.1:5000/，未登录时应看到深色 Hero 着陆页

- [ ] **Step 3: Commit**

```bash
git add templates/landing.html
git commit -m "feat: add dark tech hero landing page"
```

---

### Task 2: 更新首页路由

**Files:**
- Modify: `app.py` — `index()` 路由

- [ ] **Step 1: 修改 `/` 路由，未登录渲染 landing.html**

```python
@app.route("/")
def index():
    if "username" in session:
        return render_template("index.html", username=session["username"])
    return render_template("landing.html")
```

- [ ] **Step 2: 验证** — 清除 session (退出登录)，访问 `/` 应看到 landing.html；登录后应看到 index.html

- [ ] **Step 3: Commit**

```bash
git add app.py
git commit -m "fix: route / to landing.html when not logged in"
```

---

### Task 3: 替换 index.html 为深色主题

**Files:**
- Modify: `templates/index.html` — 移除 Bootstrap CSS CDN，添加深色 CSS 变量体系

- [ ] **Step 1: 修改 `<head>` 中的 CSS CDN 和 `<style>`**

移除第 6 行 Bootstrap CSS CDN：
```html
<link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.7/dist/css/bootstrap.min.css" rel="stylesheet">
```
替换为完整的深色主题 `<style>` 块。CSS 覆盖以下区域：

```css
:root {
    --bg: #0f172a;
    --card: #1e293b;
    --border: #334155;
    --accent: #e94560;
    --accent-hover: #ff6b81;
    --success: #10b981;
    --warning: #f59e0b;
    --danger: #ef4444;
    --text: #e2e8f0;
    --text2: #94a3b8;
    --text3: #64748b;
}
* { box-sizing: border-box; }
body { background: var(--bg); color: var(--text); font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif; margin: 0; }

/* Navbar */
.navbar { background: var(--card) !important; border-bottom: 1px solid var(--border); padding: 10px 0; }
.navbar-brand { color: var(--accent) !important; font-weight: 700; }
.navbar .nav-link { color: var(--text2) !important; }
.navbar .nav-link:hover { color: var(--text) !important; }

/* Upload zone */
.upload-zone { background: var(--card); border: 2px dashed var(--border); border-radius: 12px; padding: 48px 24px; text-align: center; cursor: pointer; transition: all 0.2s; }
.upload-zone:hover, .upload-zone.dragover { border-color: var(--accent); background: #1a2740; }
.upload-zone .icon { font-size: 48px; color: var(--text3); margin-bottom: 12px; }
.upload-zone h5 { color: var(--text); }
.upload-zone p { color: var(--text3); }

/* Toolbar */
.toolbar { background: var(--card); border-radius: 8px; padding: 8px 14px; display: none; align-items: center; gap: 6px; flex-wrap: wrap; }
.toolbar.show { display: flex; }
.view-toggle .btn { background: transparent; border: 1px solid var(--border); color: var(--text2); border-radius: 6px; padding: 6px 14px; font-size: 13px; cursor: pointer; }
.view-toggle .btn.active { background: var(--accent); border-color: var(--accent); color: #fff; }
.view-toggle .btn:hover:not(.active) { border-color: var(--text2); }

/* Buttons */
.btn { border-radius: 6px; font-size: 13px; font-weight: 500; cursor: pointer; transition: all 0.15s; }
.btn-primary { background: var(--accent); border-color: var(--accent); color: #fff; }
.btn-primary:hover { background: var(--accent-hover); border-color: var(--accent-hover); }
.btn-outline-primary { background: transparent; border: 1px solid var(--border); color: var(--text2); }
.btn-outline-primary:hover, .btn-outline-primary.active { background: var(--accent); border-color: var(--accent); color: #fff; }
.btn-outline-secondary { background: transparent; border: 1px solid var(--border); color: var(--text2); }
.btn-outline-secondary:hover { border-color: var(--text2); color: var(--text); }
.btn-outline-danger { background: transparent; border: 1px solid var(--danger); color: var(--danger); }
.btn-outline-warning { background: transparent; border: 1px solid var(--warning); color: var(--warning); }
.btn-success { background: var(--success); border-color: var(--success); color: #fff; }
.btn-sm { padding: 4px 10px; font-size: 12px; }

/* Cards */
.card { background: var(--card); border: 1px solid var(--border); border-radius: 8px; }
.card-header { background: transparent; border-bottom: 1px solid var(--border); color: var(--text); font-weight: 600; }
.card-body { color: var(--text2); }

/* Table */
#table-container { overflow-x: auto; }
.table { width: 100%; border-collapse: collapse; font-size: 13px; color: var(--text); }
.table thead th { background: var(--bg); color: var(--text2); font-weight: 600; padding: 10px 12px; text-align: left; border-bottom: 2px solid var(--border); cursor: pointer; white-space: nowrap; }
.table tbody td { padding: 8px 12px; border-bottom: 1px solid var(--border); }
.table tbody tr:hover { background: var(--card); }
.table-striped tbody tr:nth-child(even) { background: rgba(30, 41, 59, 0.5); }

/* Form controls */
.form-control, .form-select { background: var(--bg); border: 1px solid var(--border); color: var(--text); border-radius: 6px; padding: 8px 12px; font-size: 13px; }
.form-control:focus, .form-select:focus { border-color: var(--accent); outline: none; box-shadow: 0 0 0 3px rgba(233,69,96,0.15); }
.form-control-sm { padding: 4px 8px; font-size: 12px; }

/* Alerts */
.alert { border-radius: 8px; padding: 12px 16px; font-size: 14px; }
.alert-danger { background: rgba(239,68,68,0.15); border: 1px solid rgba(239,68,68,0.3); color: #fca5a5; }
.alert-success { background: rgba(16,185,129,0.15); border: 1px solid rgba(16,185,129,0.3); color: #6ee7b7; }

/* Stats */
.stat-card { background: var(--card); border: 1px solid var(--border); border-radius: 8px; text-align: center; }
.stat-card .value { font-size: 24px; font-weight: 700; color: var(--accent); }
.stat-card .label { font-size: 13px; color: var(--text3); }
.stat-card .detail { font-size: 11px; color: var(--text3); }

/* Missing bar */
.missing-bar { height: 6px; border-radius: 3px; }
.missing-bar.high { background: var(--danger); }
.missing-bar.medium { background: var(--warning); }
.missing-bar.low { background: var(--accent); }
.missing-bar.none { background: var(--success); }

/* Heatmap */
.heatmap-cell { text-align: center; padding: 6px 10px; font-size: 13px; font-weight: 600; min-width: 60px; border: 1px solid var(--border); }
.heatmap-table { border-collapse: collapse; font-size: 13px; }
.heatmap-table th { text-align: center; padding: 6px 8px; background: var(--card); font-size: 12px; max-width: 100px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--text2); }

/* Filter panel */
#filter-panel { display: none; }
#filter-panel.show { display: block; }
#filter-panel .card { background: var(--card); border-color: var(--accent); }
.filter-row { display: flex; align-items: center; gap: 6px; margin-bottom: 4px; }

/* Chart controls */
.chart-controls { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
.chart-type { background: transparent; border: 1px solid var(--border); color: var(--text2); border-radius: 6px; padding: 4px 12px; font-size: 12px; cursor: pointer; }
.chart-type.active { background: var(--accent); border-color: var(--accent); color: #fff; }

/* Pagination */
#pagination-bar { background: var(--card); padding: 8px 12px; border-radius: 8px; }
#pagination-btns .btn { min-width: 36px; background: transparent; border: 1px solid var(--border); color: var(--text2); }
#pagination-btns .btn.btn-primary { background: var(--accent); border-color: var(--accent); color: #fff; }
#pagination-btns .btn:disabled { opacity: 0.4; }

/* Dropdown */
.dropdown-menu { background: var(--card); border: 1px solid var(--border); border-radius: 8px; }
.dropdown-item { color: var(--text2); font-size: 13px; }
.dropdown-item:hover { background: var(--bg); color: var(--text); }

/* Loading / spinner */
.spinner-border { color: var(--accent); }
.text-primary { color: var(--accent) !important; }
.text-muted { color: var(--text3) !important; }
.text-success { color: var(--success) !important; }
.text-danger { color: var(--danger) !important; }

/* Misc */
hr { border-color: var(--border); }
.navbar-dark { background: var(--card) !important; }
.bg-light { background: var(--card) !important; }
a { color: var(--accent); }
```

- [ ] **Step 2: 保留 Bootstrap JS CDN**（在 `<script>` 标签前）

确认第 296 行附近保留：
```html
<script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.7/dist/js/bootstrap.bundle.min.js"></script>
```

- [ ] **Step 3: 更新 Chart.js 实例的 options** — 在 JS 中所有 `new Chart()` 调用处添加深色主题配置

每个 Chart 实例的 `options` 中添加：
```javascript
scales: {
    x: { 
        ticks: { color: '#94a3b8' }, 
        grid: { color: 'rgba(51,65,85,0.5)' } 
    },
    y: { 
        ticks: { color: '#94a3b8' }, 
        grid: { color: 'rgba(51,65,85,0.5)' } 
    }
},
plugins: {
    legend: { labels: { color: '#94a3b8' } }
}
```

- [ ] **Step 4: 验证** — 登录后上传测试 CSV，确认所有视图（表格/图表/统计/分析）正常渲染，深色主题生效

- [ ] **Step 5: Commit**

```bash
git add templates/index.html
git commit -m "feat: replace Bootstrap CSS with dark tech theme for workspace"
```

---

### Task 4: 更新登录页配色

**Files:**
- Modify: `templates/login.html` — 修改 background gradient 和卡片配色

- [ ] **Step 1: 修改 body 背景渐变**

将：
```css
background: linear-gradient(135deg, #0d6efd 0%, #6610f2 100%);
```
改为：
```css
background: linear-gradient(135deg, #0f172a 0%, #1e293b 100%);
```

- [ ] **Step 2: 新增 CSS 变量** — 在 `<style>` 顶部添加：

```css
:root {
    --bg: #0f172a;
    --card: #1e293b;
    --border: #334155;
    --accent: #e94560;
    --text: #e2e8f0;
    --text2: #94a3b8;
    --gray-100: #1e293b;
    --gray-200: #334155;
    --gray-600: #94a3b8;
}
```

- [ ] **Step 3: 修改卡片背景**

将 `.login-card` 的 `background: #fff` 改为 `background: var(--card)`

- [ ] **Step 4: 修改文字颜色**

- `.login-header h3`: `color: #212529` → `color: var(--text)`
- `.login-header p`: 保持 `var(--gray-600)`（已指向 `#94a3b8`）
- `.footer-link`: `color: var(--gray-600)` — OK

- [ ] **Step 5: 修改输入框**

- `.form-floating-custom .form-control`: `border: 2px solid var(--gray-200)` 不变，`background: var(--gray-100)` → 已指向深色，`color: #212529` → 添加 `color: var(--text)`
- `.form-floating-custom .form-control:focus`: `background: #fff` → `background: var(--card)`
- `.form-floating-custom label`: `color: var(--gray-600)` — OK

- [ ] **Step 6: 修改图标圆圈**

`.login-header .icon-circle`: `background: var(--primary-light)` — 需改为 `background: rgba(233,69,96,0.15); color: var(--accent);`

- [ ] **Step 7: Commit**

```bash
git add templates/login.html
git commit -m "feat: dark theme for login page"
```

---

### Task 5: 更新注册页配色

**Files:**
- Modify: `templates/register.html` — 同 login.html 的配色方案

- [ ] **Step 1: 应用与 login.html 完全相同的配色修改**

即：背景渐变、CSS 变量、卡片背景、文字颜色、输入框、图标圆圈

- [ ] **Step 2: Commit**

```bash
git add templates/register.html
git commit -m "feat: dark theme for register page"
```

---

### Task 6: 端到端验证

- [ ] **Step 1: 启动 Flask 并验证全流程**

1. 访问 `/` → 看到深色 Hero 着陆页
2. 点击"免费注册" → 深色注册页 → 注册新用户
3. 注册成功后点击"立即登录" → 深色登录页 → 登录
4. 登录后首页 → 深色工作台 → 上传 CSV
5. 切换 4 个视图（表格/图表/统计/分析）—— 全部深色
6. 测试筛选 + 排序 + 导出

- [ ] **Step 2: Commit (如有残留修改)**

```bash
git add -A && git commit -m "chore: final dark theme verification tweaks"
```
