import os
import asyncio
import json
from playwright.async_api import async_playwright
import playwright_stealth
from loguru import logger

# Paths
BASE_DIR = os.path.dirname(__file__)
SESSION_DIR = os.path.join(BASE_DIR, ".youtube_session")
COOKIES_FILE = os.path.join(BASE_DIR, "youtube_cookies.json")
TASKS_FILE = os.path.join(BASE_DIR, "upload_tasks.json")

def map_cookies(cookies):
    """
    Maps Chrome Extension cookie format to Playwright format.
    """
    mapped = []
    for c in cookies:
        cookie = {
            "name": c["name"],
            "value": c["value"],
            "domain": c["domain"],
            "path": c["path"],
            "httpOnly": c.get("httpOnly", False),
            "secure": c.get("secure", False),
        }
        if "expirationDate" in c:
            cookie["expires"] = c["expirationDate"]
        
        ss = c.get("sameSite")
        if ss == "no_restriction":
            cookie["sameSite"] = "None"
        elif ss in ["lax", "strict"]:
            cookie["sameSite"] = ss.capitalize()
        mapped.append(cookie)
    return mapped

async def get_browser_context(p, headless=True):
    """
    Creates a browser context with persistent storage and optional cookie injection.
    """
    context = await p.chromium.launch_persistent_context(
        user_data_dir=SESSION_DIR,
        headless=headless,
        args=["--disable-blink-features=AutomationControlled"]
    )
    
    # Inject cookies if they exist and session is fresh
    if os.path.exists(COOKIES_FILE):
        logger.info(f"Injecting cookies from {COOKIES_FILE}...")
        with open(COOKIES_FILE, 'r') as f:
            raw_cookies = json.load(f)
        await context.add_cookies(map_cookies(raw_cookies))
        
    return context

async def upload_and_schedule(context, task):
    """
    Uploads a single video using the provided context.
    """
    page = await context.new_page()
    await playwright_stealth.stealth(page)
    
    video_path = task["video_path"]
    title = task["title"]
    description = task["description"]
    schedule_date = task["schedule_date"]
    schedule_time = task["schedule_time"]

    try:
        logger.info(f"Uploading: {title}")
        await page.goto("https://studio.youtube.com")
        
        # Verify login
        if "login" in page.url:
            logger.error("Session/Cookies expired. Please log in manually once.")
            return False

        # Click 'CREATE' -> 'Upload videos'
        await page.click("#create-icon")
        await page.click("#upload-icon")
        
        # File Upload
        async with page.expect_file_chooser() as fc_info:
            await page.click("#select-files-button")
        file_chooser = await fc_info.value
        await file_chooser.set_files(video_path)
        
        # Details
        await page.wait_for_selector("#title-textarea", timeout=60000)
        await page.fill("#title-textarea", title)
        await page.fill("#description-textarea", description)
        
        # Next loop
        for _ in range(3):
            await page.click("#next-button")
            await asyncio.sleep(2)
        
        # Visibility/Schedule
        logger.info(f"Scheduling for {schedule_date} at {schedule_time}")
        await page.click("#schedule-radio-button")
        
        await page.click("#datepicker-trigger")
        await page.fill("input[aria-label='Date']", schedule_date)
        await page.press("input[aria-label='Date']", "Enter")
        
        await page.click("input[aria-label='Time']")
        await page.fill("input[aria-label='Time']", schedule_time)
        await page.press("input[aria-label='Time']", "Enter")
        
        await page.click("#done-button")
        logger.success(f"Video scheduled: {title}")
        return True
        
    except Exception as e:
        logger.exception(f"Upload failed for {title}: {e}")
        return False
    finally:
        await page.close()

async def main():
    if not os.path.exists(TASKS_FILE):
        logger.error(f"Task file not found: {TASKS_FILE}")
        return

    async with async_playwright() as p:
        # Launch once and use same context for all tasks
        context = await get_browser_context(p, headless=False)
        
        with open(TASKS_FILE, 'r') as f:
            tasks = json.load(f)

        for task in tasks:
            if task.get("status") == "pending":
                success = await upload_and_schedule(context, task)
                if success:
                    task["status"] = "scheduled"
        
        # Save updated status
        with open(TASKS_FILE, 'w') as f:
            json.dump(tasks, f, indent=2, ensure_ascii=False)
            
        await context.close()

if __name__ == "__main__":
    asyncio.run(main())
