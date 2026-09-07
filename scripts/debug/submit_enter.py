import asyncio
from playwright.async_api import async_playwright

async def submit_enter():
    async with async_playwright() as p:
        b = await p.chromium.connect_over_cdp('http://127.0.0.1:9223')
        ctx = b.contexts[0]
        page = [pg for pg in ctx.pages if "linkedin.com" in pg.url][0]
        
        # Focus password field and press Enter
        pass_input = page.locator('input[type="password"]:visible').first
        await pass_input.focus()
        await page.keyboard.press("Enter")
        print("Pressed Enter on password field!")
        
        await asyncio.sleep(8)
        print("Current URL:", page.url)
        await page.screenshot(path="D:/job_application_system/job_search_system/post_submit.png")
        print("Saved screenshot to post_submit.png")

if __name__ == '__main__':
    asyncio.run(submit_enter())
