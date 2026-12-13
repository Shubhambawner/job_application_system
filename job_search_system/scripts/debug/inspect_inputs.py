import asyncio
from playwright.async_api import async_playwright

async def inspect_inputs():
    async with async_playwright() as p:
        b = await p.chromium.connect_over_cdp('http://127.0.0.1:9223')
        ctx = b.contexts[0]
        page = [pg for pg in ctx.pages if "linkedin.com" in pg.url][0]
        
        inputs = await page.evaluate('''() => {
            return Array.from(document.querySelectorAll('input')).map(i => ({
                id: i.id,
                name: i.name,
                type: i.type,
                placeholder: i.placeholder,
                autocomplete: i.autocomplete,
                ariaLabel: i.getAttribute('aria-label'),
                className: i.className,
                isVisible: i.offsetParent !== null
            }));
        }''')
        print("INPUTS FOUND:", inputs)

if __name__ == '__main__':
    asyncio.run(inspect_inputs())
