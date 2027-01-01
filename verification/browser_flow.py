"""Playwright against Next.js, the live local API and the private smoke database."""
import asyncio
import os
import shutil
import socket
from pathlib import Path

import httpx
from playwright.async_api import async_playwright


async def check_study_session(page):
    """Exercise the mobile UI with deterministic study and review responses."""
    card = dict(question="Which property makes a transaction all or nothing?",
                choices=["Atomicity", "Isolation", "Durability", "Consistency"],
                answer="Atomicity", explanation="A transaction commits every change together or rolls them all back.",
                references=[dict(title="Transactions and recovery.pdf", page=1,
                                 quote="All changes in a transaction succeed together or none take effect.")],
                reviews=0, review_id="fixture")
    study = "**/notebooks/*/study"
    review = "**/notebooks/*/review"
    await page.route(study, lambda route: route.fulfill(json=[card]))
    await page.route(review, lambda route: route.fulfill(json=[dict(card, reviews=1, due=4102444800000)]))
    trigger = page.get_by_role("button", name="Study tools").first
    dialog = page.get_by_role("dialog", name="Study tools")

    async def click(label):
        await dialog.get_by_role("button", name=label, exact=True).click(timeout=5000)

    await trigger.press("Enter")
    await click("Quiz")
    await click("Isolation")
    await dialog.get_by_text("Correct answer — Atomicity").wait_for()
    assert await dialog.locator(".study-result").evaluate("el => el === document.activeElement")
    await page.screenshot(path="docs/images/quiz.png", animations="disabled")
    await page.set_viewport_size({"width": 320, "height": 568})
    await dialog.locator("summary").click()
    assert await dialog.evaluate("el => el.scrollWidth <= el.clientWidth")
    await click("Finish")
    await dialog.get_by_text("Quiz complete · 0 of 1 correct").wait_for()
    await page.set_viewport_size({"width": 390, "height": 844})
    await click("Flashcards")
    await click("Reveal answer")
    await page.screenshot(path="docs/images/flashcards.png", animations="disabled")
    await click("Remembered · 5 min")
    await dialog.get_by_text("Reviews complete", exact=False).wait_for()
    await page.keyboard.press("Escape")
    await dialog.wait_for(state="hidden")
    assert await trigger.evaluate("el => el === document.activeElement")
    await page.unroute(study)
    await page.unroute(review)
    print("Mobile quiz, flashcards and keyboard focus verified with fixture responses")


async def run_browser(api, password, *, upload_pdf=False):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    env = {k: os.environ[k] for k in ("PATH", "HOME")}
    env.update(BACKEND_URL=api, NEXT_TELEMETRY_DISABLED="1")
    server = await asyncio.create_subprocess_exec(
        "node", "node_modules/next/dist/bin/next", "dev", "-H", "127.0.0.1", "-p", str(port),
        cwd=Path("frontend"), env=env, start_new_session=True)
    try:
        async with httpx.AsyncClient(timeout=90, trust_env=False) as http:
            async with asyncio.timeout(120):
                while server.returncode is None:
                    try:
                        (await http.get(base)).raise_for_status()
                        break
                    except httpx.ConnectError:
                        await asyncio.sleep(.25)
                else:
                    raise RuntimeError("Next failed to start")
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(executable_path=shutil.which("chromium"))
            page = await browser.new_page(viewport={"width": 1440, "height": 900})
            page.set_default_timeout(30000)
            await page.goto(base, wait_until="domcontentloaded")
            shots = os.environ.get("STUDYLM_SCREENSHOTS") == "1"
            if shots:
                await page.get_by_test_id("navbar-signin-btn").wait_for()
                await page.evaluate("document.fonts.ready")
                await page.screenshot(path="docs/images/landing.png", animations="disabled")
            await page.get_by_test_id("hero-citation-3").click()
            assert await page.get_by_test_id("hero-inspector-source").inner_text() == "Retrieval practice"
            await page.get_by_test_id("hero-get-started-btn").click()
            if shots:
                await page.get_by_test_id("signin-modal").wait_for()
                await page.screenshot(path="docs/images/sign-in.png", animations="disabled")
            await page.get_by_test_id("credentials-identifier-input").fill("alpha")
            await page.get_by_test_id("credentials-password-input").fill(password)
            async with page.expect_response("**/auth/login") as login:
                await page.get_by_test_id("credentials-signin-btn").click()
            assert (await login.value).status == 200
            dashboard = page.get_by_test_id("notebook-dashboard")
            await dashboard.wait_for()
            await dashboard.get_by_test_id("new-notebook-trigger-btn").click()
            await page.get_by_test_id("notebook-title-input").press("Escape")
            await page.get_by_test_id("new-notebook-modal").wait_for(state="hidden")
            await dashboard.get_by_test_id("new-notebook-trigger-btn").click()
            await page.get_by_test_id("notebook-title-input").fill("Database Systems")
            async with page.expect_response(lambda r: r.request.method == "POST" and
                                            r.url.rstrip("/").endswith("/notebooks")) as created:
                await page.get_by_test_id("create-notebook-submit-btn").click()
            response = await created.value
            assert response.status == 201
            await page.get_by_text("Database Systems", exact=True).first.wait_for()
            notebook_id = (await response.json())["id"]
            created_ids = [notebook_id]
            await page.get_by_test_id("sidebar-notebooks").click()
            for title in ("Cognitive Psychology", "Computer Networks"):
                await dashboard.get_by_test_id("new-notebook-trigger-btn").click()
                await page.get_by_test_id("notebook-title-input").fill(title)
                async with page.expect_response(lambda r: r.request.method == "POST" and
                                                r.url.rstrip("/").endswith("/notebooks")) as extra:
                    await page.get_by_test_id("create-notebook-submit-btn").click()
                created_ids.append((await (await extra.value).json())["id"])
                await page.get_by_test_id("notebook-switcher-btn").get_by_text(title).wait_for()
                await page.get_by_test_id("sidebar-notebooks").click()
            search = dashboard.get_by_role("searchbox")
            await search.fill("no matches here")
            await dashboard.get_by_text("No notebooks match your search.").wait_for()
            await search.fill("database")
            card = dashboard.get_by_role("button", name="Database Systems").first
            await card.wait_for()
            assert await dashboard.get_by_text("Computer Networks").count() == 0
            await search.fill("")
            await dashboard.get_by_text("Computer Networks").wait_for()
            await search.blur()
            if shots:
                await page.screenshot(path="docs/images/notebooks.png", animations="disabled")
            await card.click()
            await page.get_by_test_id("notebook-switcher-btn").get_by_text("Database Systems").wait_for()
            await page.go_back()
            await dashboard.wait_for()
            await page.go_forward()
            await page.get_by_test_id("sidebar-notebooks").wait_for()
            await page.get_by_role("button", name="Study tools").first.click()
            study = page.get_by_role("dialog", name="Study tools")
            assert await study.get_by_role("button", name="Quiz").is_disabled()
            await page.keyboard.press("Escape")
            await study.wait_for(state="hidden")
            print("dashboard creation, filtering and history verified")
            if upload_pdf:
                from pdf_flow import document_folder
                pdf = document_folder() / "tstlmot1.pdf"
                async with page.expect_response(lambda r: r.request.method == "POST" and
                                                r.url.endswith("/sources")) as uploaded:
                    await page.get_by_test_id("file-input").first.set_input_files(pdf)
                assert (await uploaded.value).status == 201
                await page.get_by_test_id("status-badge-ready").first.wait_for(timeout=60000)
                assert pdf.stem in await page.get_by_test_id("source-title").first.inner_text()
                print("Browser upload and worker readiness verified")
            if shots:
                from app.database import AsyncSessionLocal
                from app.models import Message, Notebook, Source
                import json
                from sqlalchemy import delete
                async with AsyncSessionLocal() as db:
                    book = await db.get(Notebook, notebook_id)
                    src = Source(notebook_id=book.id, user_id=book.user_id, title="Transactions and recovery.pdf",
                                 source_type="pdf", page_count=2, storage_key_or_url=f"{book.id}/sample.pdf",
                                 summary_status="ready", summary="Atomicity, isolation and crash recovery.", status="ready")
                    from handout import make_pdf
                    from app.services.storage_service import LOCAL_STORAGE_DIR, purge_source_page_cache
                    sample = Path(LOCAL_STORAGE_DIR) / src.storage_key_or_url
                    make_pdf(sample)
                    db.add(src)
                    await db.flush()
                    citation = dict(marker_id=1, source_id=src.id, source_title=src.title,
                                    source_type="pdf", page_number=1, bboxes=[[.065, .253, .84, .324]], start_seconds=None,
                                    deep_link=f"/sources/{src.id}/view#page=1",
                                    quote="Atomicity guarantees that all changes in a transaction succeed together or none take effect.")
                    for role, content in [
                        ("user", "Why does a bank transfer need a transaction?"),
                        ("assistant", "A transfer has two writes. One account is debited and the other is credited. **Atomicity** keeps them together. If either write fails, the database rolls both back. [[cite:1]]"),
                        ("user", "What if the server crashes after commit?"),
                        ("assistant", "**Durability** protects a committed transfer. The database can replay changes from its write-ahead log during recovery. [[cite:2]]")]:
                        refs = [citation, dict(citation, marker_id=2, page_number=2,
                                deep_link=f"/sources/{src.id}/view#page=2",
                                quote="Durability means committed changes survive a crash.")]
                        db.add(Message(notebook_id=book.id, role=role, content=content,
                                       citations_json=json.dumps(refs if role == "assistant" else [])))
                    await db.commit()
                    await page.goto(base + "/?view=workspace", wait_until="domcontentloaded")
                    await page.get_by_test_id("citation-pill").first.hover()
                    await page.get_by_test_id("citation-quote").wait_for()
                    await page.get_by_test_id("citation-pill").first.click()
                    await page.mouse.move(500, 625)
                    await page.get_by_test_id("pdf-highlight-0").first.wait_for()
                    await page.wait_for_timeout(800)
                    await page.screenshot(path="docs/images/workspace.png", animations="disabled")
                    await page.set_viewport_size({"width": 390, "height": 844})
                    await page.get_by_test_id("mobile-tab-chat").click()
                    await page.get_by_test_id("chat-input").wait_for()
                    assert await page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                    await page.screenshot(path="docs/images/mobile.png", animations="disabled")
                    await check_study_session(page)
                    await page.get_by_test_id("citation-pill").last.click()
                    await page.get_by_test_id("mobile-surface-inspector").wait_for()
                    await page.locator("#pdf-page-2 [data-testid=pdf-highlight-0]").wait_for()
                    await page.set_viewport_size({"width": 1440, "height": 900})
                    await page.get_by_test_id("workspace-desktop-layout").wait_for()
                    await page.get_by_test_id("citation-pill").last.click()
                    await page.locator("#pdf-page-2 [data-testid=pdf-highlight-0]").wait_for()
                    sample.unlink()
                    sample.parent.rmdir()
                    purge_source_page_cache(book.user_id, src.id)
                    await db.execute(delete(Source).where(Source.id == src.id))
                    await db.commit()
            await page.get_by_test_id("sidebar-notebooks").click()
            await dashboard.get_by_role("button", name="Sign out").click()
            await page.get_by_test_id("landing-page").wait_for()
            await page.go_back()
            await page.get_by_test_id("landing-page").wait_for()
            assert not await dashboard.is_visible()
            await page.go_back()
            await page.get_by_test_id("landing-page").wait_for()
            assert not await page.get_by_test_id("workspace-desktop-layout").is_visible()
            await browser.close()
            return created_ids
    finally:
        if server.returncode is None:
            import signal
            os.killpg(server.pid, signal.SIGTERM)
        await server.wait()
