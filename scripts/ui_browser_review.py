"""Test the task-first UI with the actual local API; no live model calls."""
from pathlib import Path
from playwright.sync_api import expect, sync_playwright

BASE = "http://127.0.0.1:5173"
OUT = Path("artifacts/ui")
OUT.mkdir(parents=True, exist_ok=True)

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=1)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(BASE + "/repositories")
    expect(page.get_by_role("heading", name="仓库管理")).to_be_visible()
    with page.expect_response(lambda r: "/api/v1/repositories/demo" in r.url and r.request.method == "POST") as response:
        page.get_by_role("button", name="导入修复演示").click()
    assert response.value.ok, response.value.text()
    repo = response.value.json()
    expect(page.get_by_text("仓库已导入")).to_be_visible()
    page.goto(BASE + "/")
    expect(page.get_by_role("heading", name="今天，修复什么？")).to_be_visible()
    expect(page.locator("#home-repo")).to_have_value(repo["id"])
    expect(page.get_by_text("当前为 Mock / Scripted 模式", exact=False)).to_be_visible()
    assert page.locator("html").get_attribute("data-theme") == "light"
    page.screenshot(path=str(OUT / "home-light.png"), full_page=True)
    page.get_by_role("button", name="切换深色主题").click()
    assert page.locator("html").get_attribute("data-theme") == "dark"
    page.screenshot(path=str(OUT / "home-dark.png"), full_page=True)
    page.get_by_role("button", name="切换浅色主题").click()
    page.get_by_role("button", name="运行修复演示").click()
    expect(page.locator("#home-goal")).to_have_value("演示：修复 average 空输入缺陷")
    with page.expect_response(lambda r: r.url.endswith("/api/v1/tasks") and r.request.method == "POST") as response:
        page.get_by_role("button", name="启动任务").click()
    assert response.value.ok, response.value.text()
    task = response.value.json()
    expect(page.get_by_role("heading", name="演示：修复 average 空输入缺陷")).to_be_visible(timeout=15000)
    expect(page.locator(".story-event").first).to_be_visible(timeout=20000)
    page.screenshot(path=str(OUT / "task-story.png"), full_page=True)
    page.get_by_role("button", name="执行路径", exact=True).click()
    expect(page.get_by_role("heading", name="执行路径")).to_be_visible()
    expect(page.locator(".flow-node").first).to_be_visible(timeout=20000)
    page.locator(".flow-node").first.click()
    expect(page.locator(".flow-detail")).to_be_visible()
    page.screenshot(path=str(OUT / "execution-path.png"), full_page=True)
    page.get_by_role("button", name="源码", exact=True).click()
    expect(page.locator("#source-picker")).to_be_visible()
    page.locator("#source-picker").select_option("calculator.py")
    expect(page.locator(".source-view")).to_be_visible()
    page.screenshot(path=str(OUT / "source-evidence.png"), full_page=True)
    for route, heading in [
        ("/repositories", "仓库管理"), ("/history", "任务历史"),
        ("/code", "代码浏览"), ("/tests", "测试中心"), ("/patches", "补丁审查"),
        ("/knowledge", "知识检索"), ("/benchmarks", "算法评测"), ("/logs", "执行日志"),
        ("/settings", "系统设置"),
    ]:
        page.goto(BASE + route)
        expect(page.get_by_role("heading", name=heading, exact=True)).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), route
    page.goto(BASE + "/history")
    page.get_by_role("link", name="演示：修复 average 空输入缺陷", exact=False).click()
    expect(page.get_by_role("heading", name="演示：修复 average 空输入缺陷")).to_be_visible()
    assert task["id"] in page.url
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto(BASE + "/")
    expect(page.get_by_role("heading", name="今天，修复什么？")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    page.screenshot(path=str(OUT / "home-mobile.png"), full_page=True)
    assert not errors, errors
    browser.close()
print("Task-first browser smoke passed; screenshots saved to", OUT)
