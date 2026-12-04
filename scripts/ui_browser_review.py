"""Browser smoke and screenshots against the actual local API (scripted mode).
No model service is called; Docker demo tests are handled by their own CI.
"""
from pathlib import Path
from playwright.sync_api import expect, sync_playwright

BASE = "http://127.0.0.1:5173"
OUT = Path("artifacts/ui")
OUT.mkdir(parents=True, exist_ok=True)

with sync_playwright() as playwright:
    browser = playwright.chromium.launch()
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
    expect(page.get_by_role("heading", name="项目总览")).to_be_visible()
    expect(page.get_by_text("当前运行 Mock / Scripted Provider", exact=False)).to_be_visible()
    assert page.locator("html").get_attribute("data-theme") == "light"
    page.screenshot(path=str(OUT / "overview-light.png"), full_page=True)
    page.get_by_role("button", name="切换深色主题").click()
    assert page.locator("html").get_attribute("data-theme") == "dark"
    page.screenshot(path=str(OUT / "overview-dark.png"), full_page=True)
    page.get_by_role("button", name="切换浅色主题").click()
    page.goto(BASE + "/tasks?repository_id=" + repo["id"])
    expect(page.get_by_role("heading", name="Agent 工作台")).to_be_visible()
    expect(page.locator("#task-repo")).to_have_value(repo["id"])
    page.get_by_role("button", name="填入示例目标").click()
    expect(page.locator("#goal")).to_have_value("演示：修复 average 空输入缺陷")
    page.screenshot(path=str(OUT / "agent-workspace.png"), full_page=True)
    page.goto(BASE + "/code?repository_id=" + repo["id"])
    expect(page.get_by_role("heading", name="代码浏览")).to_be_visible()
    page.get_by_role("button", name="calculator.py", exact=False).first.click()
    expect(page.locator(".source-view")).to_be_visible()
    page.screenshot(path=str(OUT / "source-explorer.png"), full_page=True)
    for route, heading in [
        ("/", "项目总览"), ("/repositories", "仓库管理"), ("/tasks", "Agent 工作台"),
        ("/code", "代码浏览"), ("/tests", "测试中心"), ("/patches", "补丁审查"),
        ("/knowledge", "知识检索"), ("/benchmarks", "算法评测"), ("/logs", "执行日志"),
        ("/settings", "系统设置"),
    ]:
        page.goto(BASE + route)
        expect(page.get_by_role("heading", name=heading, exact=True)).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), route
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto(BASE + "/")
    expect(page.get_by_role("heading", name="项目总览")).to_be_visible()
    expect(page.get_by_text("当前运行 Mock / Scripted Provider", exact=False)).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    page.screenshot(path=str(OUT / "overview-mobile.png"), full_page=True)
    assert not errors, errors
    browser.close()
print("Browser smoke passed; screenshots saved to", OUT)
