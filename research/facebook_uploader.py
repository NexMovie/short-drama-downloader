import os
import asyncio
import json
from playwright.async_api import async_playwright
from playwright_stealth import Stealth
from loguru import logger

# Paths
BASE_DIR = os.path.dirname(__file__)
SESSION_DIR = os.path.join(BASE_DIR, ".facebook_session")
COOKIES_FILE = os.path.join(BASE_DIR, "movie_page_cookie.json")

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

async def get_browser_context(p, headless=False):
    """
    Creates a browser context with persistent storage and cookie injection.
    """
    os.makedirs(SESSION_DIR, exist_ok=True)
    
    context = await p.chromium.launch_persistent_context(
        user_data_dir=SESSION_DIR,
        headless=headless,
        args=["--disable-blink-features=AutomationControlled"]
    )
    
    # Inject cookies if they exist
    if os.path.exists(COOKIES_FILE):
        logger.info(f"Injecting cookies from {COOKIES_FILE}...")
        with open(COOKIES_FILE, 'r') as f:
            raw_cookies = json.load(f)
        await context.add_cookies(map_cookies(raw_cookies))
        
    return context

async def facebook_upload(context, video_path, title, description):
    """
    Uploads a video as a REEL to a Facebook Page using Meta Business Suite.
    """
    page = await context.new_page()
    await Stealth().apply_stealth_async(page)
    
    try:
        logger.info(f"Uploading Reel to Facebook: {title}")
        
        # Meta Business Suite often redirects, so we try multiple times or wait for it to settle
        composer_url = "https://business.facebook.com/latest/reels_composer"
        await page.goto(composer_url, wait_until="networkidle")
        await asyncio.sleep(5) # Give it time to settle after redirects
        
        if "reels_composer" not in page.url:
             logger.warning(f"Redirected to {page.url} instead of reels_composer. Trying to find 'Reel' option...")
        
        # Wait for either 'Add video' for Reels or the general composer
        logger.info("Waiting for upload button...")
        
        # Try to find and click the Add Video button to trigger file chooser
        # Meta uses multiple variations of these buttons
        upload_success = False
        selectors = [
            "input[type='file']",
            "div[role='button']:has-text('Add video')",
            "div[role='button']:has-text('Add Video')",
            "div[role='button']:has-text('Upload')",
        ]
        
        for sel in selectors:
            try:
                if sel == "input[type='file']":
                    # Try setting directly if it's already there
                    await page.set_input_files(sel, video_path, timeout=5000)
                    upload_success = True
                    break
                else:
                    # Try clicking to open chooser
                    btn = page.locator(sel).first
                    if await btn.is_visible(timeout=5000):
                        async with page.expect_file_chooser(timeout=10000) as fc_info:
                            await btn.click()
                        file_chooser = await fc_info.value
                        await file_chooser.set_files(video_path)
                        upload_success = True
                        break
            except:
                continue
                
        if not upload_success:
             # Final fallback
             logger.warning("Could not find upload button with standard selectors, searching for file input globally...")
             await page.locator("input[type='file']").set_input_files(video_path)
        
        logger.info("Video file uploaded.")

        # Wait for details to load
        logger.info("Filling Reel details...")
        # For Reels, there is a large description box
        try:
            desc_sel = "div[contenteditable='true'], [placeholder*='reel'], [aria-label*='reel'], [placeholder='What is your video about?']"
            await page.wait_for_selector(desc_sel, timeout=60000)
            
            full_text = f"{title}\n\n{description}"
            # Focus and type
            await page.click(desc_sel)
            # Clear if there's anything
            await page.keyboard.press("Control+A")
            await page.keyboard.press("Backspace")
            await page.keyboard.type(full_text)
            logger.info("Reel details filled.")
        except Exception as e:
            logger.error(f"Failed to fill description: {e}")

        # Navigation through Publishing steps
        logger.info("Progressing through publishing steps...")
        for step in range(1, 6):
            # Meta often uses "Next" then eventually "Share" or "Publish"
            btn = page.locator("div[role='button']:has-text('Next'), div[role='button']:has-text('Share'), div[role='button']:has-text('Publish')").first
            
            if await btn.is_visible(timeout=20000):
                text = await btn.inner_text()
                logger.info(f"Step {step}: Found button '{text}'")
                
                # Wait for button to be ACTIONABLE
                for i in range(15):
                    if await btn.is_enabled():
                        break
                    logger.info(f"Waiting for '{text}' button to become enabled... {i+1}")
                    await asyncio.sleep(2)
                
                # Click the button
                logger.info(f"Clicking '{text}'...")
                await btn.click()
                
                # If we clicked Share or Publish, we now wait for the final dialog
                if "Share" in text or "Publish" in text:
                    logger.info(f"Clicked {text}. Now waiting for the final processing dialog...")
                    
                    # Wait for the specific confirmation dialog
                    target_msg = "Once your reel has finished processing, it will be published and you will be notified."
                    logger.info(f"Waiting for message: '{target_msg}'")
                    
                    found_confirmation = False
                    for i in range(60): # 2 minutes total
                        try:
                            if await page.get_by_text(target_msg, exact=False).is_visible(timeout=1000):
                                logger.success("Confirmed: Processing dialog is visible.")
                                found_confirmation = True
                                break
                        except:
                            pass
                           
                        if not found_confirmation:
                            # Secondary check for title
                            if await page.get_by_text("Reel processing", exact=False).is_visible(timeout=100):
                                logger.success("Confirmed: 'Reel processing' title is visible.")
                                found_confirmation = True
                                break
                            
                            logger.info(f"Waiting for confirmation dialog... {i+1}/60")
                            await asyncio.sleep(2)
                    
                    if not found_confirmation:
                        logger.warning("Timed out waiting for confirmation dialog.")
                    else:
                        # User requested a 5s delay before clicking done
                        logger.info("Message found. Waiting 5 seconds before clicking 'Done'...")
                        await asyncio.sleep(5)
                        
                        try:
                            done_selectors = [
                                "div[role='button']:has-text('Done')",
                                "button:has-text('Done')",
                                "div[role='button']:has-text('OK')",
                                "div[role='button']:has-text('Close')"
                            ]
                            
                            clicked_done = False
                            for sel in done_selectors:
                                btn_done = page.locator(sel).first
                                if await btn_done.is_visible(timeout=3000):
                                    logger.info(f"Clicking final '{await btn_done.inner_text()}' button...")
                                    await btn_done.click()
                                    clicked_done = True
                                    break
                            
                            if not clicked_done:
                                logger.warning("Could not find a 'Done' button to click.")
                            else:
                                await asyncio.sleep(3) # Wait for dialog to close
                        except Exception as e:
                            logger.error(f"Error clicking Done button: {e}")
                    
                    # Break the step loop as we are finished
                    break
                else:
                    # If it was just "Next", wait a bit for the next screen to load
                    logger.info("Moving to next step...")
                    await asyncio.sleep(5)
            else:
                logger.warning("No action button (Next/Share/Publish) found.")
                break
        
        # Final screenshot to confirm the result
        final_sc = os.path.join(BASE_DIR, "facebook_publish_status.png")
        await page.screenshot(path=final_sc)
        logger.info(f"Final status screenshot saved to {final_sc}")
        
        logger.success("Reel process finished!")
        return True

    except Exception as e:
        logger.exception(f"Facebook upload failed: {e}")
        sc_path = os.path.join(BASE_DIR, "facebook_reel_error.png")
        await page.screenshot(path=sc_path)
        logger.info(f"Screenshot saved to {sc_path}")
        return False
    finally:
        await page.close()

async def main():
    # Example task
    video_path = "/Users/sokhorn/Sokhorn/selfLearning/tauri/audioService/storage/parallel_batch/Si Jenius Tak Sadar Diri-Mute/KH_dub_Si Jenius Tak Sadar Diri_Ep001.mp4"
    title = "ស្មានថាខ្លួនឯងអន់ តែការពិតខ្លាំងដល់ថ្នាក់គ្រូខ្លាច?"
    description = "គ្រូកំហូច! 👀 មាត់ស្ដីឲ្យសិស្សថាអន់ តែការពិតសិស្សម្នាក់នេះខ្លាំងដល់ថ្នាក់ចង់លើសគ្រូទៅទៀត! 😱 គ្រូដេញចុះភ្នំទាំងបង្ខំដើម្បីឲ្យសិស្សទៅជួបគូដណ្ដឹង និងហ្វឹកហាត់ជីវិតពិត។ តើអ្នកទាំងអស់គ្នាគិតថា គាត់នឹងដឹងខ្លួនថាខ្លាំងនៅពេលណា? 👇 ខំមិនចាក់ស្រាយទាំងអស់គ្នា! 🇰🇭 \n\n#រឿងចិន #កំពូលអ្នកខ្លាំង #សម្រាយរឿង #រឿងនិយាយខ្មែរ #TikTokCambodia"
    
    if not os.path.exists(video_path):
        logger.error(f"Video not found at: {video_path}")
        return

    async with async_playwright() as p:
        context = await get_browser_context(p, headless=False)
        success = await facebook_upload(context, video_path, title, description)
        
        if success:
            logger.info("Facebook upload task finished successfully.")
        else:
            logger.error("Facebook upload task failed.")
            
        logger.info("Press ENTER to close...")
        await asyncio.to_thread(input)
        await context.close()

if __name__ == "__main__":
    asyncio.run(main())
