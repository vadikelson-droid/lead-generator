"""Google Maps scraper using Playwright"""
import asyncio
import re
import random
import sys
from playwright.async_api import async_playwright
from config import SCROLL_PAUSE, USER_AGENTS


def _print(text: str, **kwargs):
    """Safe print for cp1251 terminal"""
    try:
        print(text, **kwargs)
    except UnicodeEncodeError:
        print(text.encode("ascii", errors="replace").decode("ascii"), **kwargs)


async def scrape_google_maps(query: str, limit: int = 100, headless: bool = True) -> list[dict]:
    """
    Scrape business listings from Google Maps.
    Step 1: Scroll and collect all listing URLs
    Step 2: Open each URL in a new tab to extract details
    """
    results = []

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=headless)
        context = await browser.new_context(
            user_agent=random.choice(USER_AGENTS),
            locale="en-US",
            viewport={"width": 1280, "height": 900},
        )
        page = await context.new_page()

        # Go to Google Maps and search
        url = f"https://www.google.com/maps/search/{query.replace(' ', '+')}"
        _print(f"[*] Opening Google Maps: {query}")
        await page.goto(url, wait_until="networkidle", timeout=30000)

        # Accept cookies / consent if prompted
        for _ in range(3):
            try:
                for text in ["Accept all", "Accept", "Aceptar todo", "Reject all"]:
                    btn = page.locator(f"button:has-text('{text}')")
                    if await btn.count() > 0:
                        await btn.first.click()
                        await page.wait_for_timeout(1500)
                        break
            except Exception:
                pass

        await page.wait_for_timeout(3000)

        # Find results panel
        feed_selector = None
        for selector in [
            'div[role="feed"]',
            'div[role="main"] div[tabindex="-1"]',
            'div.m6QErb[aria-label]',
            'div.m6QErb.DxyBCb',
        ]:
            try:
                await page.wait_for_selector(selector, timeout=5000)
                feed_selector = selector
                _print(f"[*] Found results panel: {selector}")
                break
            except Exception:
                continue

        if not feed_selector:
            _print("[*] Retrying with alternate URL...")
            alt_url = f"https://www.google.com/maps/search/{query.replace(' ', '%20')}/"
            await page.goto(alt_url, wait_until="domcontentloaded", timeout=30000)
            await page.wait_for_timeout(5000)
            for selector in ['div[role="feed"]', 'div.m6QErb']:
                try:
                    await page.wait_for_selector(selector, timeout=5000)
                    feed_selector = selector
                    break
                except Exception:
                    continue

        if not feed_selector:
            _print("[!] Could not find results panel")
            await browser.close()
            return results

        # STEP 1: Scroll and collect URLs + names
        _print(f"[*] Scrolling to load listings (target: {limit})...")
        prev_count = 0
        no_new_count = 0

        while no_new_count < 5:
            await page.evaluate(f'''
                const feed = document.querySelector('{feed_selector}');
                if (feed) feed.scrollTop = feed.scrollHeight;
            ''')
            await page.wait_for_timeout(SCROLL_PAUSE * 1000)

            end_text = await page.query_selector("text=You've reached the end of the list")
            if end_text:
                _print("[*] Reached end of list")
                break

            items = await page.query_selector_all('a[href*="/maps/place/"]')
            count = len(items)
            if count >= limit:
                break
            if count == prev_count:
                no_new_count += 1
            else:
                no_new_count = 0
            prev_count = count
            _print(f"  Found {count} listings...", end="\r")

        # Collect all URLs and names from the list
        listings_data = await page.evaluate(r'''(limit) => {
            const items = document.querySelectorAll('a[href*="/maps/place/"]');
            const data = [];
            for (let i = 0; i < Math.min(items.length, limit); i++) {
                data.push({
                    name: items[i].getAttribute('aria-label') || '',
                    url: items[i].getAttribute('href') || '',
                });
            }
            return data;
        }''', limit)

        _print(f"\n[*] Collected {len(listings_data)} URLs. Extracting details...")

        # STEP 2: Open each URL in a new tab (batches of 5 for speed)
        batch_size = 5
        for batch_start in range(0, len(listings_data), batch_size):
            batch = listings_data[batch_start:batch_start + batch_size]

            # Open all tabs in batch
            tabs = []
            for item_data in batch:
                if item_data["url"]:
                    tab = await context.new_page()
                    try:
                        await tab.goto(item_data["url"], wait_until="domcontentloaded", timeout=12000)
                    except Exception:
                        pass
                    tabs.append((tab, item_data))
                else:
                    tabs.append((None, item_data))

            # Wait for pages to settle
            await asyncio.sleep(2.5)

            # Extract data from each tab
            for tab, item_data in tabs:
                idx = batch_start + tabs.index((tab, item_data))
                name = item_data["name"][:50]
                _print(f"  [{idx+1}/{len(listings_data)}] {name}", end="\r")

                biz = {
                    "name": item_data["name"],
                    "address": "",
                    "phone": "",
                    "website": "",
                    "rating": "",
                    "reviews": "",
                    "category": "",
                }

                if tab:
                    try:
                        # Wait for key elements with 3s timeout
                        try:
                            await tab.wait_for_selector(
                                'button[data-item-id], a[data-item-id="authority"]',
                                timeout=3000
                            )
                        except Exception:
                            pass

                        details = await tab.evaluate('''() => {
                            const r = { phone: '', website: '', address: '', category: '', rating: '', reviews: '' };

                            // Website
                            const webLink = document.querySelector('a[data-item-id="authority"]');
                            if (webLink) r.website = webLink.href || '';

                            // Data-item-id buttons
                            for (const btn of document.querySelectorAll('button[data-item-id]')) {
                                const id = btn.getAttribute('data-item-id') || '';
                                const text = btn.innerText?.trim() || '';
                                if (id.includes('phone') || id.startsWith('phone:')) r.phone = text;
                                else if (id.includes('address') || id.startsWith('address')) r.address = text;
                            }

                            // Fallback aria-labels
                            if (!r.phone) {
                                const pb = document.querySelector('button[aria-label*="Phone"]');
                                if (pb) r.phone = (pb.getAttribute('aria-label') || '').replace(/Phone:?\\s*/i, '').trim();
                            }
                            if (!r.address) {
                                const ab = document.querySelector('button[aria-label*="Address"]');
                                if (ab) r.address = (ab.getAttribute('aria-label') || '').replace(/Address:?\\s*/i, '').trim();
                            }

                            // Category
                            const cb = document.querySelector('button[jsaction*="category"]');
                            if (cb) r.category = cb.innerText?.trim() || '';

                            // Rating
                            const rat = document.querySelector('div.F7nice span[aria-hidden="true"]');
                            if (rat) r.rating = rat.innerText?.trim() || '';

                            // Reviews
                            const rev = document.querySelector('div.F7nice span span');
                            if (rev) r.reviews = rev.innerText?.trim().replace(/[()]/g, '') || '';

                            return r;
                        }''')

                        biz.update({k: v for k, v in details.items() if v})

                    except Exception as e:
                        pass

                    try:
                        await tab.close()
                    except Exception:
                        pass

                results.append(biz)

        await browser.close()

    _print(f"\n[+] Scraped {len(results)} businesses")
    return results


if __name__ == "__main__":
    import sys
    query = " ".join(sys.argv[1:]) if len(sys.argv) > 1 else "restaurants Barcelona"
    results = asyncio.run(scrape_google_maps(query, limit=20, headless=False))
    for r in results:
        _print(f"\n{r['name']}")
        _print(f"  Phone: {r['phone']}")
        _print(f"  Web: {r['website']}")
        _print(f"  Addr: {r['address']}")
