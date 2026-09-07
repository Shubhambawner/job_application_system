import asyncio
from playwright.async_api import async_playwright

async def close_browser():
    try:
        async with async_playwright() as p:
            b = await p.chromium.connect_over_cdp('http://127.0.0.1:9223')
            await b.close()
            print("Successfully closed search browser via CDP.")
    except Exception as e:
        print(f"Browser close notice: {e}")

if __name__ == '__main__':
    asyncio.run(close_browser())
