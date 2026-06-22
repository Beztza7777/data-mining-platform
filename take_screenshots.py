"""自动截图脚本 — 使用 Playwright 捕获所有运行页面"""
from playwright.sync_api import sync_playwright
import os

SCREENSHOT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "screenshots")
os.makedirs(SCREENSHOT_DIR, exist_ok=True)
BASE_URL = "http://127.0.0.1:5000"

def take_screenshot(page, name):
    path = os.path.join(SCREENSHOT_DIR, name)
    page.screenshot(path=path, full_page=True)
    print(f"  ✓ {name}")

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    context = browser.new_context(viewport={"width": 1280, "height": 800})
    page = context.new_page()

    # ===== 1. 注册页面 =====
    page.goto(f"{BASE_URL}/register", wait_until="networkidle")
    take_screenshot(page, "01-register-page.png")

    # 填写注册表单
    page.fill('input[name="username"]', "screenshot_user")
    page.fill('input[name="password"]', "test123456")
    page.fill('input[name="confirm_password"]', "test123456")
    page.click('button[type="submit"]')
    page.wait_for_timeout(1000)
    take_screenshot(page, "02-register-result.png")

    # ===== 2. 登录页面 =====
    page.goto(f"{BASE_URL}/login", wait_until="networkidle")
    take_screenshot(page, "03-login-page.png")

    # 登录
    page.fill('input[name="username"]', "screenshot_user")
    page.fill('input[name="password"]', "test123456")
    page.click('button[type="submit"]')
    page.wait_for_timeout(1500)
    page.goto(f"{BASE_URL}/", wait_until="networkidle")
    take_screenshot(page, "04-login-result-home.png")

    # ===== 3. 上传文件 =====
    import tempfile
    csv_content = "产品,销量,单价,地区\n手机,120,2999,华东\n电脑,80,5999,华北\n平板,65,1999,华南\n手机,95,2899,华北\n电脑,55,6199,华东\n平板,40,2099,西南\n电视,30,4599,华北\n电视,25,4799,华南\n耳机,200,299,华东\n耳机,180,259,西南"
    tmp = tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8')
    tmp.write(csv_content)
    tmp.close()

    # 设置文件上传
    file_input = page.locator('input[type="file"]')
    file_input.set_input_files(tmp.name)
    page.wait_for_timeout(2000)

    # ===== 4. 表格视图 =====
    take_screenshot(page, "05-table-view.png")

    # 翻到第2页测试分页
    per_page = page.locator("#per-page-select")
    if per_page.count():
        per_page.select_option("20")
        page.wait_for_timeout(500)
    take_screenshot(page, "06-table-pagination.png")

    # ===== 5. 图表视图 =====
    page.click('button[data-view="chart"]')
    page.wait_for_timeout(500)
    take_screenshot(page, "07-chart-bar.png")

    # 饼图
    page.click('button[data-chart="pie"]')
    page.wait_for_timeout(500)
    take_screenshot(page, "08-chart-pie.png")

    # 散点图
    page.click('button[data-chart="scatter"]')
    page.wait_for_timeout(500)
    take_screenshot(page, "09-chart-scatter.png")

    # ===== 6. 统计视图 =====
    page.click('button[data-view="stats"]')
    page.wait_for_timeout(800)
    take_screenshot(page, "10-stats-view.png")

    # ===== 7. 分析视图 — 分类统计 =====
    page.click('button[data-view="analysis"]')
    page.wait_for_timeout(500)
    # 选择分类列
    cat_sel = page.locator("#cat-col-select")
    if cat_sel.count():
        cat_sel.select_option("地区")
        page.click("#cat-analyze-btn")
        page.wait_for_timeout(1000)
    take_screenshot(page, "11-categorical-stats.png")

    # ===== 8. 相关性分析 =====
    page.click("#corr-analyze-btn")
    page.wait_for_timeout(800)
    take_screenshot(page, "12-correlation.png")

    # ===== 9. 异常值检测 =====
    outlier_sel = page.locator("#outlier-col-select")
    if outlier_sel.count():
        outlier_sel.select_option("销量")
        page.click("#outlier-detect-btn")
        page.wait_for_timeout(1000)
    take_screenshot(page, "13-outliers.png")

    # ===== 10. K-Means 聚类 =====
    page.locator("#cluster-k").fill("3")
    page.click("#cluster-run-btn")
    page.wait_for_timeout(1500)
    take_screenshot(page, "14-kmeans-cluster.png")

    # ===== 11. 筛选与排序 =====
    page.click('button[data-view="table"]')
    page.wait_for_timeout(300)
    page.click("#filter-toggle-btn")
    page.wait_for_timeout(300)
    page.click("#add-filter-btn")
    page.wait_for_timeout(300)
    take_screenshot(page, "15-filter-panel.png")

    # ===== 12. 数据清洗 =====
    page.click("#filter-toggle-btn")  # close filter
    page.wait_for_timeout(200)
    # Inject a clean so we can see result
    page.evaluate("""async () => {
        const resp = await fetch('/api/clean', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({action: 'drop_null'})
        });
        // Reload to show result
    }""")
    page.wait_for_timeout(500)
    page.goto(f"{BASE_URL}/", wait_until="networkidle")
    page.wait_for_timeout(500)
    take_screenshot(page, "16-cleaned-data.png")

    # ===== 13. 搜索 =====
    search = page.locator("#table-search")
    if search.count():
        search.fill("手机")
        page.wait_for_timeout(800)
        take_screenshot(page, "17-search-results.png")

    # ===== 14. 导出 =====
    # Just show the dropdown
    page.click('button:has-text("导出")')
    page.wait_for_timeout(300)
    take_screenshot(page, "18-export-dropdown.png")

    # ===== 15. AI 分析 =====
    page.click("#ai-btn")
    page.wait_for_timeout(2000)
    take_screenshot(page, "19-ai-insight.png")

    # Cleanup
    os.unlink(tmp.name)
    browser.close()

    print(f"\n✅ 所有截图已保存到: {SCREENSHOT_DIR}")
    print("共 19 张截图")
