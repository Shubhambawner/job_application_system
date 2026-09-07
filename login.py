import asyncio
import json
import logging
import random
from pathlib import Path
from playwright.async_api import async_playwright

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("LinkedInAuth")

async def login_to_linkedin():
    cred_file = Path(__file__).resolve().parent / "credentials.json"
    creds = json.loads(cred_file.read_text(encoding="utf-8"))
    li_creds = creds.get("sources", {}).get("linkedin.com", {})
    username = li_creds.get("username")
    password = li_creds.get("password")

    async with async_playwright() as p:
        logger.info("Connecting to search browser on port 9223...")
        browser = await p.chromium.connect_over_cdp("http://127.0.0.1:9223")
        ctx = browser.contexts[0]
        
        # Open or reuse page
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()
        
        logger.info("Navigating to https://www.linkedin.com/login...")
        await page.goto("https://www.linkedin.com/login", wait_until="domcontentloaded", timeout=45000)
        await asyncio.sleep(2.5)

        logger.info("Typing username (%s)...", username)
        email_input = page.locator('input[type="email"]:visible').first
        await email_input.click()
        await email_input.fill(username)
        await asyncio.sleep(random.uniform(0.5, 1.0))

        logger.info("Typing password...")
        pass_input = page.locator('input[type="password"]:visible').first
        await pass_input.click()
        await pass_input.fill(password)
        await asyncio.sleep(random.uniform(0.5, 1.0))

        logger.info("Pressing Enter to submit...")
        await pass_input.focus()
        await page.keyboard.press("Enter")

        logger.info("Waiting for post-login transition...")
        await asyncio.sleep(8)

        url = page.url
        logger.info("Post-login URL: %s", url)
        await page.screenshot(path="D:/job_application_system/job_search_system/post_login.png")
        logger.info("Saved screenshot to post_login.png")

if __name__ == "__main__":
    asyncio.run(login_to_linkedin())
