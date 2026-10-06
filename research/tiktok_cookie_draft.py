import json
import os
import sys
import time
import random
from playwright.sync_api import sync_playwright

def remove_task_from_json(task_path, video_path):
    """Removes a successfully uploaded task from the JSON file."""
    if not os.path.exists(task_path):
        return
    try:
        with open(task_path, 'r', encoding='utf-8') as f:
            tasks = json.load(f)
        
        target_abs = os.path.abspath(video_path)
        new_tasks = [t for t in tasks if t.get('video_path') and os.path.abspath(t.get('video_path')) != target_abs]
        
        with open(task_path, 'w', encoding='utf-8') as f:
            json.dump(new_tasks, f, ensure_ascii=False, indent=2)
        print(f"🗑️  Task removal verified for: {os.path.basename(video_path)}")
    except Exception as e:
        print(f"⚠️  Could not update task list: {e}")

def process_uploads(task_list, cookies_path, tasks_path=None, headless=True):
    """Processes multiple uploads from a list of tasks."""
    with sync_playwright() as p:
        print(f"🚀 Launching TikTok browser (Headless: {headless})...")
        # Headless=True means no window will open
        browser = p.chromium.launch(headless=headless)
        context = browser.new_context()

        # Load cookies
        print(f"🍪 Loading cookies from {os.path.basename(cookies_path)}...")
        with open(cookies_path, 'r') as f:
            cookies = json.load(f)
            for cookie in cookies:
                if 'expirationDate' in cookie:
                    cookie['expires'] = cookie.pop('expirationDate')
                if 'sameSite' in cookie:
                    ss = str(cookie['sameSite']).lower()
                    if ss in ['no_restriction', 'unspecified', 'null', 'none']: 
                        cookie['sameSite'] = 'None'
                    elif ss in ['lax', 'strict']:
                        cookie['sameSite'] = ss.capitalize()
                    else:
                        del cookie['sameSite']
                for key in list(cookie.keys()):
                    if cookie[key] is None:
                        del cookie[key]
            context.add_cookies(cookies)

        for i, task in enumerate(task_list):
            video_path = task.get('video_path')
            description = task.get('description', 'Uploaded via Automation')
            
            print(f"\n--- Processing Task {i+1}/{len(task_list)} ---")
            
            if not video_path or not os.path.exists(video_path):
                print(f"⚠️  Error: Video file not found. Skipping...")
                continue
                
            ext = os.path.splitext(video_path)[1].lower()
            if ext not in ['.mp4', '.mov', '.webm', '.mkv']:
                print(f"⚠️  Error: {ext} format not supported. Skipping...")
                continue

            page = context.new_page()
            try:
                print("🌐 Navigating to TikTok Studio Upload...")
                page.goto("https://www.tiktok.com/tiktokstudio/upload?from=webapp", wait_until="domcontentloaded", timeout=60000)
                
                print("🔍 Finding upload button...")
                file_input = page.wait_for_selector('input[type="file"]', state="attached", timeout=30000)

                print(f"📤 Uploading: {video_path}")
                file_input.set_input_files(video_path)

                print("⏳ Waiting for video processing (up to 3 min)...")
                page.wait_for_selector('button:has-text("Post"), button:has-text("Schedule")', state="visible", timeout=180000)

                print(f"✍️  Setting caption...")
                caption_box = page.locator('div[contenteditable="true"], div[data-content-editor="true"]').first
                caption_box.focus()
                
                # Use Meta+A on Mac or Control+A on others
                page.keyboard.press("Meta+A")
                page.keyboard.press("Backspace")
                page.keyboard.type(description)

                print("🔒 Enabling Schedule toggle...")
                schedule_toggle = page.get_by_text("Schedule video", exact=False)
                if schedule_toggle.is_visible():
                    schedule_toggle.click()
                    time.sleep(2) # Wait for page to refresh

                print("💾 Clicking final button to save video...")
                final_btn = page.locator('button:has-text("Schedule"), button:has-text("Post"), button:has-text("Save as draft"), button:has-text("Finish")').last
                
                if final_btn.is_visible() and final_btn.is_enabled():
                    final_btn.click()
                    print("✅ Final button clicked. Verifying success...")
                    
                    try:
                        page.wait_for_selector('text="Uploaded", text="scheduled", text="success", text="Manage posts"', timeout=45000)
                        print("🎉 Video successfully saved to TikTok!")
                        if tasks_path:
                            remove_task_from_json(tasks_path, video_path)
                    except:
                        print("⚠️ Success verification timed out, but the order was sent.")
                        if tasks_path:
                             remove_task_from_json(tasks_path, video_path)
                else:
                    print("❌ Final save button was not clickable.")

                time.sleep(5)
                page.close()

                if i < len(task_list) - 1:
                    sleep_time = random.randint(30, 60)
                    print(f"🛡️ Safeguard: Waiting {sleep_time}s before next task...")
                    time.sleep(sleep_time)
                
            except Exception as e:
                print(f"❌ Failed task {i+1}: {e}")
                if not page.is_closed(): page.close()

        print("\n" + "="*40)
        print("🏁 ALL BATCH TASKS COMPLETED.")
        print("="*40)
        
        if not headless:
            input("\nPress Enter to close the browser session...")
        browser.close()

if __name__ == "__main__":
    base_dir = os.path.dirname(os.path.abspath(__file__))
    cookies_path = os.path.join(base_dir, 'cookies.json')
    tasks_path = os.path.join(base_dir, 'upload_tasks.json')
    
    # Toggle Headless mode
    is_headless = "--show" not in sys.argv
    
    if len(sys.argv) >= 2 and sys.argv[1] != "--show":
        # CLI Mode
        video = sys.argv[1]
        desc = sys.argv[2] if len(sys.argv) > 2 else ""
        process_uploads([{"video_path": video, "description": desc}], cookies_path, headless=is_headless)
    elif os.path.exists(tasks_path):
        # JSON Mode
        print(f"📂 Loading batch tasks from {os.path.basename(tasks_path)}...")
        with open(tasks_path, 'r', encoding='utf-8') as f:
            tasks_list = json.load(f)
            process_uploads(tasks_list, cookies_path, tasks_path, headless=is_headless)
    else:
        print("Usage error.")
