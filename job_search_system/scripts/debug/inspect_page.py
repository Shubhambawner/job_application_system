import asyncio
from playwright.async_api import async_playwright

async def inspect():
    async with async_playwright() as p:
        b = await p.chromium.connect_over_cdp('http://127.0.0.1:9223')
        ctx = b.contexts[0]
        pages = ctx.pages
        print(f"Total open pages: {len(pages)}")
        for i, page in enumerate(pages):
            print(f"Page {i}: URL = {page.url} | Title = {await page.title()}")
        
        # Take screenshot of the last page
        if pages:
            last_page = pages[-1]
            await last_page.screenshot(path="D:/job_application_system/job_search_system/login_page.png")
            print("Saved screenshot to login_page.png")

if __name__ == '__main__':
    asyncio.run(inspect())
