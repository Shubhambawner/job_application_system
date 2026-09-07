import asyncio
import logging
from playwright.async_api import async_playwright

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("SubmitOTP")

async def submit_otp(code: str):
    async with async_playwright() as p:
        logger.info("Connecting to search browser on port 9223...")
        browser = await p.chromium.connect_over_cdp("http://127.0.0.1:9223")
        ctx = browser.contexts[0]
        page = [pg for pg in ctx.pages if "checkpoint" in pg.url or "challenge" in pg.url or "linkedin.com" in pg.url][0]
        
        logger.info("Current URL: %s", page.url)
        logger.info("Filling verification code: %s", code)
        pin_input = page.locator('input[name="pin"], input#input__email_verification_pin, input[type="text"]:visible, input:visible').first
        await pin_input.click()
        await pin_input.fill(code)
        await asyncio.sleep(1)

        logger.info("Submitting verification code...")
        submit_btn = page.locator('button[type="submit"]:visible, button:has-text("Submit")').first
        await submit_btn.click()

        logger.info("Waiting for redirect...")
        await asyncio.sleep(8)

        logger.info("Post-OTP URL: %s", page.url)
        await page.screenshot(path="D:/job_application_system/job_search_system/post_otp.png")
        logger.info("Saved screenshot to post_otp.png")

if __name__ == "__main__":
    asyncio.run(submit_otp("233010"))
