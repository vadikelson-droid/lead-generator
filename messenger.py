"""WhatsApp Web messenger via Playwright"""
import asyncio
import random
import re
import urllib.parse
from pathlib import Path
from playwright.async_api import async_playwright
from config import WA_DELAY_MIN, WA_DELAY_MAX, WA_SESSION_DIR, WA_TEMPLATES


def _print(text: str, **kwargs):
    try:
        print(text, **kwargs)
    except UnicodeEncodeError:
        print(text.encode("ascii", errors="replace").decode("ascii"), **kwargs)


COUNTRY_CODES = {
    "Spain": "34", "France": "33", "Germany": "49", "Italy": "39",
    "Portugal": "351", "Netherlands": "31", "Belgium": "32", "UK": "44",
    "Poland": "48", "Czech Republic": "420", "Austria": "43",
    "Switzerland": "41", "Sweden": "46", "Norway": "47", "Denmark": "45",
    "USA": "1", "Canada": "1", "Mexico": "52", "Brazil": "55",
    "Argentina": "54", "Ukraine": "380", "Turkey": "90", "Greece": "30",
    "Croatia": "385", "Romania": "40",
}


def normalize_phone(phone: str, country: str = "") -> str:
    """Clean phone number: keep only digits and leading +.
    If no country code detected, prepend code based on country name."""
    if not phone:
        return ""
    phone = phone.strip()
    digits = re.sub(r"[^\d+]", "", phone)

    # Already has international code
    if digits.startswith("+"):
        if len(digits) < 9:
            return ""
        return digits

    # Remove leading zeros (local format like 0647...)
    digits = digits.lstrip("0")

    if not digits:
        return ""

    # Check if digits already start with a known country code
    if country:
        code = COUNTRY_CODES.get(country, "")
        if code and not digits.startswith(code):
            digits = code + digits

    digits = "+" + digits

    # Need at least 8 digits (without +)
    if len(digits) < 9:
        return ""
    return digits


def format_message(template: str, lead: dict, city: str = "") -> str:
    """Fill template placeholders with lead data"""
    name = lead.get("name", "").strip()
    issues = lead.get("issues", "").strip()
    if not issues:
        issues = "algunas areas de mejora"
    return template.format(name=name, issues=issues, city=city)


SESSION_DIR = Path(__file__).parent / WA_SESSION_DIR


async def _open_whatsapp(p, log):
    """Open WhatsApp Web and wait for login. Returns (browser, page) or (None, None)."""
    SESSION_DIR.mkdir(exist_ok=True)
    browser = await p.chromium.launch_persistent_context(
        user_data_dir=str(SESSION_DIR),
        headless=False,
        viewport={"width": 1280, "height": 900},
        args=["--disable-blink-features=AutomationControlled"],
    )
    page = browser.pages[0] if browser.pages else await browser.new_page()

    log("[*] Opening WhatsApp Web... Scan QR if needed")
    await page.goto("https://web.whatsapp.com", wait_until="domcontentloaded", timeout=30000)

    log("[*] Waiting for WhatsApp to be ready...")
    try:
        await page.wait_for_selector(
            'div[contenteditable="true"][data-tab="3"], canvas[aria-label]',
            timeout=120000,
        )
    except Exception:
        log("[!] WhatsApp Web did not load in time")
        await browser.close()
        return None, None

    qr = await page.query_selector('canvas[aria-label]')
    if qr:
        log("[!] QR code detected — please scan it with your phone")
        try:
            await page.wait_for_selector(
                'div[contenteditable="true"][data-tab="3"]',
                timeout=120000,
            )
            log("[+] WhatsApp logged in!")
        except Exception:
            log("[!] QR scan timeout — could not login")
            await browser.close()
            return None, None

    await page.wait_for_timeout(3000)
    log("[+] WhatsApp Web is ready!")
    return browser, page


async def check_whatsapp_numbers(
    leads: list[dict],
    on_log=None,
    on_progress=None,
    should_stop=None,
) -> list[dict]:
    """
    Check which phone numbers have WhatsApp.
    Returns list: [{"name": ..., "phone": ..., "has_whatsapp": True/False}]
    """
    results = []

    def log(msg):
        _print(msg)
        if on_log:
            on_log(msg)

    # Collect valid phones
    checkable = []
    for lead in leads:
        phone = normalize_phone(lead.get("phone", ""))
        if phone:
            checkable.append((lead, phone))

    if not checkable:
        log("[!] No valid phone numbers to check")
        return results

    log(f"[*] Checking {len(checkable)} phone numbers for WhatsApp...")

    async with async_playwright() as p:
        browser, page = await _open_whatsapp(p, log)
        if not browser:
            return results

        for idx, (lead, phone) in enumerate(checkable):
            if should_stop and should_stop():
                log(f"[!] Stopped by user after {idx} checks")
                break

            name = lead.get("name", "")[:40]

            try:
                # Use direct WhatsApp Web URL (no wa.me redirect needed)
                clean_phone = phone.lstrip('+')
                wa_url = f"https://web.whatsapp.com/send?phone={clean_phone}"
                await page.goto(wa_url, wait_until="domcontentloaded", timeout=15000)

                # Wait for either: chat input (has WA) or error popup (no WA)
                has_wa = False
                try:
                    # Race: chat loads OR error popup appears
                    result_el = await page.wait_for_selector(
                        '#main footer, '
                        'div[contenteditable="true"][data-tab="10"], '
                        'div[data-animate-modal-popup="true"], '
                        'div._3J6wB, '  # error popup container
                        'div[data-animate-modal-body="true"]',
                        timeout=12000,
                    )

                    if result_el:
                        # Check if it's the chat footer (= has WhatsApp)
                        footer = await page.query_selector('#main footer')
                        chat_input = await page.query_selector(
                            'div[contenteditable="true"][data-tab="10"]'
                        )
                        if footer or chat_input:
                            has_wa = True
                        else:
                            # It's probably the error popup — check text
                            await page.wait_for_timeout(500)
                            # Look for error popup with "OK" button
                            ok_btn = await page.query_selector(
                                'div[data-animate-modal-popup="true"] div[role="button"], '
                                'div[data-animate-modal-body="true"] div[role="button"]'
                            )
                            if ok_btn:
                                # Error popup = phone not on WhatsApp
                                has_wa = False
                                # Close the popup
                                await ok_btn.click()
                                await page.wait_for_timeout(500)
                            else:
                                # No clear signal — wait more and recheck
                                await page.wait_for_timeout(3000)
                                footer2 = await page.query_selector('#main footer')
                                input2 = await page.query_selector(
                                    'div[contenteditable="true"][data-tab="10"]'
                                )
                                has_wa = (footer2 is not None) or (input2 is not None)

                except Exception:
                    # Timeout — likely no WhatsApp or slow connection
                    # One more check before giving up
                    footer = await page.query_selector('#main footer')
                    has_wa = footer is not None

                status = "WhatsApp" if has_wa else "NO"
                log(f"  [{idx+1}/{len(checkable)}] {name} ({phone}) — {status}")
                results.append({
                    "name": lead.get("name", ""),
                    "phone": phone,
                    "category": lead.get("category", ""),
                    "issues": lead.get("issues", ""),
                    "has_whatsapp": has_wa,
                })

            except Exception as e:
                log(f"  [{idx+1}/{len(checkable)}] {name} ({phone}) — Error: {str(e)[:40]}")
                results.append({
                    "name": lead.get("name", ""),
                    "phone": phone,
                    "category": lead.get("category", ""),
                    "issues": lead.get("issues", ""),
                    "has_whatsapp": False,
                })

            if on_progress:
                on_progress(idx + 1, len(checkable))

        valid = sum(1 for r in results if r["has_whatsapp"])
        log(f"\n[+] Done! {valid}/{len(results)} numbers have WhatsApp")

        await browser.close()

    return results


async def send_whatsapp_messages(
    leads: list[dict],
    templates: dict[str, str],
    city: str = "",
    delay_min: int = WA_DELAY_MIN,
    delay_max: int = WA_DELAY_MAX,
    on_log=None,
    on_progress=None,
    should_stop=None,
) -> list[dict]:
    """
    Send WhatsApp messages to leads via WhatsApp Web.
    Returns list of results: [{"name": ..., "phone": ..., "status": "sent"/"error"/"skipped"}]
    """
    results = []

    def log(msg):
        _print(msg)
        if on_log:
            on_log(msg)

    def progress(sent, total):
        if on_progress:
            on_progress(sent, total)

    # Filter leads with valid phone numbers
    sendable = []
    for lead in leads:
        phone = normalize_phone(lead.get("phone", ""))
        if not phone:
            continue
        cat = lead.get("category", "")
        if cat not in templates or not templates[cat].strip():
            continue
        sendable.append((lead, phone, cat))

    if not sendable:
        log("[!] No leads with valid phone numbers to send")
        return results

    log(f"[*] Starting WhatsApp messaging: {len(sendable)} leads")
    log(f"[*] Delay: {delay_min}-{delay_max} sec between messages")

    async with async_playwright() as p:
        browser, page = await _open_whatsapp(p, log)
        if not browser:
            return results

        # Send messages one by one
        for idx, (lead, phone, cat) in enumerate(sendable):
            if should_stop and should_stop():
                log(f"[!] Stopped by user after {idx} messages")
                break

            name = lead.get("name", "")[:40]
            message = format_message(templates[cat], lead, city)

            log(f"  [{idx+1}/{len(sendable)}] {name} ({phone})...")

            try:
                # Use direct WhatsApp Web URL with pre-filled text
                clean_phone = phone.lstrip('+')
                encoded_msg = urllib.parse.quote(message)
                wa_url = f"https://web.whatsapp.com/send?phone={clean_phone}&text={encoded_msg}"

                await page.goto(wa_url, wait_until="domcontentloaded", timeout=15000)

                # Wait for chat to load or error popup
                try:
                    await page.wait_for_selector(
                        '#main footer, '
                        'div[contenteditable="true"][data-tab="10"], '
                        'div[data-animate-modal-popup="true"], '
                        'div[data-animate-modal-body="true"]',
                        timeout=12000,
                    )
                except Exception:
                    pass

                await page.wait_for_timeout(1500)

                # Check for error popup (invalid phone)
                ok_btn = await page.query_selector(
                    'div[data-animate-modal-popup="true"] div[role="button"], '
                    'div[data-animate-modal-body="true"] div[role="button"]'
                )
                if ok_btn:
                    log(f"    [!] Invalid phone: {phone}")
                    await ok_btn.click()
                    await page.wait_for_timeout(500)
                    results.append({"name": lead["name"], "phone": phone, "status": "invalid_phone"})
                    progress(idx + 1, len(sendable))
                    continue

                # Wait for send button to appear (text is pre-filled via URL)
                send_btn = page.locator(
                    'button[aria-label="Send"], '
                    'button[aria-label="Enviar"], '
                    'span[data-icon="send"]'
                )

                # Give it a moment to load the pre-filled message
                await page.wait_for_timeout(1000)

                if await send_btn.count() > 0:
                    await send_btn.first.click()
                    await page.wait_for_timeout(2000)
                    log(f"    [+] Sent!")
                    results.append({"name": lead["name"], "phone": phone, "status": "sent"})
                else:
                    # Fallback: try pressing Enter in the input field
                    input_field = page.locator('div[contenteditable="true"][data-tab="10"]')
                    if await input_field.count() > 0:
                        await input_field.first.press("Enter")
                        await page.wait_for_timeout(2000)
                        log(f"    [+] Sent (Enter)!")
                        results.append({"name": lead["name"], "phone": phone, "status": "sent"})
                    else:
                        log(f"    [!] Could not find send button")
                        results.append({"name": lead["name"], "phone": phone, "status": "error"})

            except Exception as e:
                log(f"    [!] Error: {str(e)[:60]}")
                results.append({"name": lead["name"], "phone": phone, "status": "error"})

            progress(idx + 1, len(sendable))

            # Random delay between messages
            if idx < len(sendable) - 1:
                delay = random.randint(delay_min, delay_max)
                log(f"    [~] Waiting {delay} sec...")
                for sec in range(delay):
                    if should_stop and should_stop():
                        break
                    await asyncio.sleep(1)

        # Summary
        sent = sum(1 for r in results if r["status"] == "sent")
        errors = sum(1 for r in results if r["status"] == "error")
        invalid = sum(1 for r in results if r["status"] == "invalid_phone")
        log(f"\n[+] Done! Sent: {sent}, Errors: {errors}, Invalid: {invalid}")

        await browser.close()

    return results
