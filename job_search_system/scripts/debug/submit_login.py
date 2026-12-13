import asyncio
from playwright.async_api import async_playwright

async def submit():
    async with async_playwright() as p:
        b = await p.chromium.connect_over_cdp('http://127.0.0.1:9223')
        ctx = b.contexts[0]
        page = [pg for pg in ctx.pages if "linkedin.com" in pg.url][0]
        
        # Click Sign in button by text or keyboard Enter
        btn = page.locator('button:has-text("Sign in")').first
        await btn.click()
        print("Clicked Sign in button!")
        
        await asyncio.sleep(8)
        print("Current URL:", page.url)
        await page.screenshot(path="D:/job_application_system/job_search_system/post_submit.png")
        print("Saved screenshot to post_submit.png")

if __name__ == '__main__':
    asyncio.run(submit())
