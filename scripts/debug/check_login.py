import asyncio
from playwright.async_api import async_playwright

async def check():
    async with async_playwright() as p:
        b = await p.chromium.connect_over_cdp('http://127.0.0.1:9223')
        ctx = b.contexts[0]
        page = await ctx.new_page()
        try:
            await page.goto('https://www.linkedin.com/feed/', timeout=30000)
            url = page.url
            is_logged_in = 'feed' in url and 'login' not in url and 'authwall' not in url
            print('CURRENT_URL:', url)
            print('IS_LOGGED_IN:', is_logged_in)
        finally:
            await page.close()

if __name__ == '__main__':
    asyncio.run(check())
