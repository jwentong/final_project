"""可选开发验收：在 Chromium 中真实操作本地页面（需要 playwright，仅测试时使用）。"""
from pathlib import Path
import json
import os
import shutil
import sys
import threading

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from frontend.server import make_server


def run():
    from playwright.sync_api import sync_playwright, expect
    server=make_server(0,demo=True)
    thread=threading.Thread(target=server.serve_forever,daemon=True)
    thread.start()
    base=f"http://127.0.0.1:{server.server_port}"
    evidence=ROOT/"docs"/"evidence"
    evidence.mkdir(parents=True,exist_ok=True)
    errors=[]
    try:
        with sync_playwright() as pw:
            executable=os.environ.get("CHROMIUM_EXECUTABLE")
            if not executable and not Path(pw.chromium.executable_path).is_file():
                executable=shutil.which("chromium") or shutil.which("chromium-browser")
            kwargs={"headless":True,"args":["--no-sandbox"]}
            if executable:
                kwargs["executable_path"]=executable
            browser=pw.chromium.launch(**kwargs)
            page=browser.new_page(viewport={"width":1440,"height":1000},device_scale_factor=1)
            page.on("pageerror",lambda exc:errors.append(str(exc)))
            page.goto(base)
            expect(page.locator("#m-running")).to_have_text("5")
            expect(page.locator("#m-waiting")).to_have_text("1")
            page.screenshot(path=str(evidence/"p4_console_initial.png"),full_page=False)
            print("初始演示：6 任务，5 执行/1 排队，拓扑和指标可见。")
            page.locator("#reset-button").click()
            expect(page.locator("#m-submitted")).to_have_text("0")
            page.locator("#submit-task").click()
            expect(page.locator("#m-running")).to_have_text("1")
            def actual():
                return page.request.get(base+"/api/state").json()
            data=actual()
            tid="T001"
            first=data["snapshot"]["active"][tid]
            page.locator("#discover-button").click()
            expect(page.locator("#discovery-result")).to_contain_text("A01、A02")
            page.locator("#step-button").click()
            expect(page.locator("#clock")).to_contain_text("001")
            page.locator(f'tr[data-node-id="{first}"] button[data-action="offline"]').click()
            expect(page.locator(f'tr[data-node-id="{first}"] .badge')).to_have_text("离线")
            data=actual()
            second=data["snapshot"]["active"][tid]
            assert first!=second
            expect(page.locator("#task-detail")).to_contain_text("中断")
            expect(page.locator("#task-detail")).to_contain_text(second)
            page.screenshot(path=str(evidence/"p4_console_failover.png"),full_page=True)
            print(f"故障改路：{tid} 原节点 {first} → 新节点 {second}，真实任务路径已更新。")
            for i in range(6):
                if actual()["metrics"]["success"]==1:
                    break
                page.locator("#next-button").click()
                # 等待实际时钟/结果变化后再发下一次事件。
                page.wait_for_function("() => !inFlight")
            expect(page.locator("#m-success")).to_have_text("1")
            data=actual()
            assert data["tasks"][0]["status"]=="success"
            assert len(data["tasks"][0]["attempts"])==2
            assert data["metrics"]["cost"]==sum(a["cost"] for a in data["tasks"][0]["attempts"])
            expect(page.locator("#events")).to_contain_text("旧回执已丢弃")
            page.screenshot(path=str(evidence/"p4_console_result.png"),full_page=True)
            print(f"成功交付：单次结果，2 次派发，总费用 {data['metrics']['cost']}，旧回执丢弃。")
            page.locator(f'tr[data-node-id="{first}"] button[data-action="recover"]').click()
            expect(page.locator(f'tr[data-node-id="{first}"] .badge')).to_have_text("在线")
            cap=page.locator(f'tr[data-node-id="{first}"] input.capacity-input')
            cap.fill("3")
            page.locator(f'tr[data-node-id="{first}"] button[data-action="capacity"]').click()
            page.wait_for_function("() => !inFlight")
            assert next(n for n in actual()["nodes"] if n["id"]==first)["capacity"]==3
            print("节点恢复与动态容量修改成功。")

            page.locator("#toggle-node-form").click()
            page.locator("#node-id").fill("A05")
            page.locator("#node-skills").fill("diagram")
            page.locator("#node-capacity").fill("1")
            page.locator("#node-delay").fill("2")
            page.locator("#node-cost").fill("1")
            page.locator("#node-form button[type=submit]").click()
            expect(page.locator('tr[data-node-id="A05"]')).to_be_visible()
            page.locator("#skill").fill("diagram")
            page.locator("#target").select_option("A05")
            page.locator("#discover-button").click()
            expect(page.locator("#discovery-result")).to_contain_text("A05")
            page.locator("#submit-task").click()
            expect(page.locator("#m-running")).to_have_text("1")
            page.locator('tr[data-task-id="T002"] button[data-action="cancel"]').click()
            expect(page.locator('tr[data-task-id="T002"] .badge')).to_have_text("已取消")
            page.locator("#mode").select_option("least_load")
            page.wait_for_function("() => !inFlight")
            assert actual()["mode"]=="least_load"
            page.locator("#workflow-button").click()
            expect(page.locator("#m-submitted")).to_have_text("6")
            expect(page.locator("#m-waiting")).to_have_text("3")
            page.locator("#task-filter").select_option("waiting")
            expect(page.locator("#tasks-body tr")).to_have_count(3)
            page.locator("#task-filter").select_option("all")
            page.locator("#play-button").click()
            page.wait_for_function("() => state.metrics.running+state.metrics.waiting===0",timeout=30000)
            expect(page.locator("#m-success")).to_have_text("5")
            with page.expect_download() as download:
                page.locator('a[href="/api/export"]').click()
            exported=json.loads(Path(download.value.path()).read_text(encoding="utf-8"))
            assert exported["log_count"]==len(exported["logs"])
            assert exported["metrics"]["success"]==5
            assert exported["snapshot"]["active"]=={}
            (evidence/"p4_browser_session.json").write_text(json.dumps(exported,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
            print("新增节点、指定路由、取消、切换模式、四任务协作、自动推进、JSON 导出均通过。")

            page.set_viewport_size({"width":390,"height":844})
            page.locator("#demo-button").click()
            expect(page.locator("#m-running")).to_have_text("5")
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            page.screenshot(path=str(evidence/"p4_console_mobile.png"),full_page=False)
            print("390px 窄屏：页面无整体横向溢出（拓扑和表格区域支持独立滚动）。")
            assert not errors, errors
            print("P4 Chromium UI 验收全部通过，无 JavaScript 页面错误。")
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


if __name__=="__main__":
    run()
