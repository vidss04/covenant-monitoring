"""Capture the prototype screenshots used in report Appendix A (results/figures/prototype_*.png).

Start the prototype first in a scratch workspace, then run this script:
    COV_WORKSPACE=/tmp/ws streamlit run app/prototype.py --server.headless true --server.port 8601 &
    python scripts/screenshot_prototype.py            # needs: pip install playwright && playwright install chromium

It replays the live-demo case (Apex Q3 2025): upload, run, analyst accepts the finding, analyst's breach signature is
refused, credit committee signs, then the audit-log tab.
"""
import asyncio
import sys
from pathlib import Path

from PIL import Image
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "demo_files"
OUT = ROOT / "results" / "figures"
URL = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8601"
TMP = Path("/tmp/cov_shots")


async def capture():
    TMP.mkdir(exist_ok=True)
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        pg = await browser.new_page(viewport={"width": 1400, "height": 4200})
        await pg.goto(URL)
        await pg.wait_for_timeout(4000)
        await pg.get_by_role("button", name="Reset workspace").click()
        await pg.wait_for_timeout(3000)
        ins = await pg.query_selector_all("input[type=file]")
        await ins[0].set_input_files(str(DEMO / "Apex_2025-09-30_financials.pdf"))
        await ins[1].set_input_files(str(DEMO / "Apex_2025-09-30_certificate.pdf"))
        await pg.wait_for_timeout(4000)
        await pg.get_by_role("button", name="Run covenant test").click()
        await pg.wait_for_timeout(10000)
        await pg.screenshot(path=str(TMP / "result.png"))
        await pg.get_by_role("button", name="Accept finding").first.click()
        await pg.wait_for_timeout(4000)
        await pg.get_by_role("button", name="Sign").first.click()  # analyst may not declare a breach
        await pg.wait_for_timeout(4000)
        await pg.screenshot(path=str(TMP / "refused.png"))
        uid = pg.get_by_label("User id")
        await uid.fill("cc.chair")
        await uid.press("Enter")
        await pg.wait_for_timeout(2500)
        await pg.get_by_role("combobox").first.click()  # sidebar Role
        await pg.wait_for_timeout(800)
        await pg.keyboard.type("credit")
        await pg.keyboard.press("Enter")
        await pg.wait_for_timeout(3000)
        await pg.get_by_role("button", name="Sign").first.click()
        await pg.wait_for_timeout(4000)
        await pg.screenshot(path=str(TMP / "signed.png"))
        await pg.get_by_role("tab", name="Audit log & memory").click()
        await pg.wait_for_timeout(4000)
        await pg.screenshot(path=str(TMP / "audit.png"))
        await browser.close()


def crop():
    # Crop boxes fit the 1400px-wide layout of app/prototype.py; adjust if the page layout changes.
    img = lambda n: Image.open(TMP / n).convert("RGB")
    img("result.png").crop((360, 640, 1340, 1880)).save(OUT / "prototype_result.png")
    top, bot = img("refused.png").crop((360, 2965, 1340, 3150)), img("signed.png").crop((360, 2970, 1340, 3045))
    both = Image.new("RGB", (980, top.height + bot.height + 6), "white")
    both.paste(top, (0, 0))
    both.paste(bot, (0, top.height + 6))
    both.save(OUT / "prototype_decision.png")
    img("audit.png").crop((360, 100, 1340, 760)).save(OUT / "prototype_audit.png")


if __name__ == "__main__":
    asyncio.run(capture())
    crop()
    print("wrote", ", ".join(f"results/figures/prototype_{n}.png" for n in ("result", "decision", "audit")))
