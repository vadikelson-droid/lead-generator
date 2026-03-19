"""Website analyzer — scores businesses by how much they need a new website"""
import re
import random
import asyncio
import ssl
import aiohttp
from bs4 import BeautifulSoup
from config import (
    SCORE_NO_WEBSITE, SCORE_CONSTRUCTOR, SCORE_NO_HTTPS, SCORE_NOT_RESPONSIVE,
    SCORE_SLOW, SCORE_NO_SOCIAL, SCORE_OLD_SITE, SCORE_GOOD_SITE,
    CONSTRUCTORS, USER_AGENTS, REQUEST_DELAY_MIN, REQUEST_DELAY_MAX,
    CATEGORY_HOT, CATEGORY_WARM,
)


def _print(text: str, **kwargs):
    try:
        print(text, **kwargs)
    except UnicodeEncodeError:
        print(text.encode("ascii", errors="replace").decode("ascii"), **kwargs)


EMAIL_REGEX = re.compile(
    r'[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}',
    re.IGNORECASE
)

SOCIAL_DOMAINS = [
    "facebook.com", "instagram.com", "twitter.com", "x.com",
    "linkedin.com", "tiktok.com", "youtube.com",
]

# Common junk emails to skip
JUNK_EMAILS = {
    "example@example.com", "email@example.com", "name@domain.com",
    "your@email.com", "info@example.com", "test@test.com",
}

# Junk email domain patterns (sentry, tracking, etc.)
JUNK_EMAIL_DOMAINS = [
    "sentry.io", "sentry.wixpress.com", "sentry-next.wixpress.com",
    "wixpress.com", "sentry.com", "bugsnag.com",
    "hotjar.com", "intercom.io", "crisp.chat",
]


async def analyze_leads(leads: list[dict], max_concurrent: int = 5) -> list[dict]:
    """
    Analyze each lead's website and assign a score.
    Adds fields: score, category, emails, issues
    """
    semaphore = asyncio.Semaphore(max_concurrent)

    # Disable SSL verification (many small business sites have bad certs)
    ssl_ctx = ssl.create_default_context()
    ssl_ctx.check_hostname = False
    ssl_ctx.verify_mode = ssl.CERT_NONE

    connector = aiohttp.TCPConnector(limit=max_concurrent, ssl=ssl_ctx)

    async with aiohttp.ClientSession(
        connector=connector,
        timeout=aiohttp.ClientTimeout(total=20, connect=10),
        headers={
            "User-Agent": random.choice(USER_AGENTS),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9,es;q=0.8",
        },
    ) as session:
        tasks = [_analyze_one(session, semaphore, lead, i, len(leads)) for i, lead in enumerate(leads)]
        results = await asyncio.gather(*tasks, return_exceptions=True)

    analyzed = []
    for lead, result in zip(leads, results):
        if isinstance(result, Exception):
            err_msg = str(result)[:80]
            _print(f"  [!] {lead.get('name', '?')}: {err_msg}")
            lead["score"] = SCORE_NO_WEBSITE
            lead["category"] = "HOT"
            lead["emails"] = ""
            lead["issues"] = f"Ошибка анализа: {err_msg}"
        else:
            lead.update(result)
        analyzed.append(lead)

    return analyzed


async def _analyze_one(session, semaphore, lead: dict, index: int, total: int) -> dict:
    """Analyze a single business"""
    async with semaphore:
        # Random delay
        await asyncio.sleep(random.uniform(REQUEST_DELAY_MIN, REQUEST_DELAY_MAX))

        website = lead.get("website", "").strip()
        name = lead.get("name", "Unknown")

        _print(f"  [{index+1}/{total}] Analyzing {name}...", end="\r")

        if not website:
            return {
                "score": SCORE_NO_WEBSITE,
                "category": "HOT",
                "emails": "",
                "issues": "Нет сайта",
            }

        # Skip social media links (not real business websites)
        skip_domains = ["instagram.com", "facebook.com", "tiktok.com", "youtube.com",
                        "twitter.com", "x.com", "linkedin.com"]
        for sd in skip_domains:
            if sd in website.lower():
                return {
                    "score": SCORE_NO_WEBSITE,
                    "category": "HOT",
                    "emails": "",
                    "issues": f"Только соцсети ({sd})",
                }

        # Skip booking widgets (not real websites)
        if any(w in website.lower() for w in ["treatwell.es", "booksy.com", "fresha.com", "sumupbookings.com"]):
            return {
                "score": SCORE_NO_WEBSITE - 5,
                "category": "HOT",
                "emails": "",
                "issues": "Только виджет записи, нет своего сайта",
            }

        score = 0
        issues = []
        emails = set()

        # Ensure URL has scheme
        if not website.startswith("http"):
            website = "https://" + website

        # Check HTTPS
        if not website.startswith("https"):
            score += SCORE_NO_HTTPS
            issues.append("Нет HTTPS")

        # Fetch the page
        try:
            async with session.get(website, allow_redirects=True, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                if resp.status >= 400:
                    return {
                        "score": SCORE_NO_WEBSITE - 5,
                        "category": "HOT",
                        "emails": "",
                        "issues": f"Сайт вернул ошибку {resp.status}",
                    }

                html = await resp.text(errors="ignore")
                final_url = str(resp.url)

                # Check content size
                content_length = len(html)
                if content_length > 500000:
                    score += SCORE_SLOW
                    issues.append("Тяжёлая страница (>500КБ HTML)")

        except aiohttp.ClientSSLError as e:
            # Retry without SSL
            try:
                http_url = website.replace("https://", "http://")
                async with session.get(http_url, allow_redirects=True, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                    html = await resp.text(errors="ignore")
                    final_url = str(resp.url)
                    score += SCORE_NO_HTTPS
                    issues.append("Ошибка SSL (плохой сертификат)")
            except Exception:
                return {
                    "score": SCORE_NO_WEBSITE - 5,
                    "category": "HOT",
                    "emails": "",
                    "issues": f"Ошибка SSL: {str(e)[:50]}",
                }
        except asyncio.TimeoutError:
            return {
                "score": SCORE_NO_WEBSITE - 5,
                "category": "HOT",
                "emails": "",
                "issues": "Таймаут сайта (>15с)",
            }
        except Exception as e:
            err = str(e)[:60]
            _print(f"    [!] {name}: fetch error: {err}")
            return {
                "score": SCORE_NO_WEBSITE - 5,
                "category": "HOT",
                "emails": "",
                "issues": f"Недоступен: {err}",
            }

        soup = BeautifulSoup(html, "lxml")

        # Check for constructor platforms
        is_constructor = False
        for constructor in CONSTRUCTORS:
            if constructor in final_url or constructor in html[:5000].lower():
                score += SCORE_CONSTRUCTOR
                issues.append(f"Сделан на {constructor}")
                is_constructor = True
                break

        # Check responsive (viewport meta)
        viewport = soup.find("meta", attrs={"name": "viewport"})
        if not viewport:
            score += SCORE_NOT_RESPONSIVE
            issues.append("Не адаптивный (нет viewport)")

        # Check for social media links
        has_social = False
        for link in soup.find_all("a", href=True):
            href = link["href"].lower()
            for social in SOCIAL_DOMAINS:
                if social in href:
                    has_social = True
                    break
            if has_social:
                break

        if not has_social:
            score += SCORE_NO_SOCIAL
            issues.append("Нет соцсетей")

        # Check for old HTML patterns
        old_patterns = [
            soup.find("table", attrs={"cellpadding": True}),  # table layout
            soup.find("font"),  # <font> tags
            soup.find("marquee"),  # marquee
            soup.find("center"),  # <center>
        ]
        if any(old_patterns):
            score += SCORE_OLD_SITE
            issues.append("Устаревший HTML (таблицы/font/marquee)")

        # Check for modern frameworks (sign of good site)
        modern_signs = 0
        if soup.find("script", src=re.compile(r"react|vue|angular|next|nuxt", re.I)):
            modern_signs += 1
        if soup.find("link", rel="preload"):
            modern_signs += 1
        if soup.find("meta", property="og:image"):
            modern_signs += 1

        if modern_signs >= 2 and not is_constructor:
            score += SCORE_GOOD_SITE
            issues.append("Современный профессиональный сайт")

        # Extract emails
        all_emails = EMAIL_REGEX.findall(html)
        for email in all_emails:
            email_lower = email.lower()
            if _is_valid_email(email_lower):
                emails.add(email_lower)

        # Also check contact/about pages for emails
        contact_emails = await _find_emails_on_subpages(session, website, soup)
        emails.update(contact_emails)

        # Final score clamping
        score = max(0, min(100, score))

        # Category
        if score >= CATEGORY_HOT:
            category = "HOT"
        elif score >= CATEGORY_WARM:
            category = "WARM"
        else:
            category = "COLD"

        return {
            "score": score,
            "category": category,
            "emails": "; ".join(sorted(emails)),
            "issues": "; ".join(issues) if issues else "ОК",
        }


async def _find_emails_on_subpages(session, base_url: str, soup: BeautifulSoup) -> set:
    """Try to find emails on contact/about pages"""
    emails = set()

    # Find contact/about links
    contact_patterns = re.compile(r"contact|contacto|kontakt|about|about-us|impressum", re.I)

    links_to_check = []
    for a in soup.find_all("a", href=True):
        href = a["href"]
        text = a.get_text(strip=True).lower()
        if contact_patterns.search(href) or contact_patterns.search(text):
            # Build full URL
            if href.startswith("http"):
                full_url = href
            elif href.startswith("/"):
                from urllib.parse import urlparse
                parsed = urlparse(base_url)
                full_url = f"{parsed.scheme}://{parsed.netloc}{href}"
            else:
                full_url = base_url.rstrip("/") + "/" + href

            if full_url not in links_to_check:
                links_to_check.append(full_url)

    # Check max 2 subpages
    for url in links_to_check[:2]:
        try:
            async with session.get(url, allow_redirects=True) as resp:
                if resp.status == 200:
                    html = await resp.text(errors="ignore")
                    found = EMAIL_REGEX.findall(html)
                    for email in found:
                        email_lower = email.lower()
                        if _is_valid_email(email_lower):
                            emails.add(email_lower)
        except Exception:
            pass

    return emails


def _is_valid_email(email: str) -> bool:
    """Filter out junk/technical emails"""
    if email in JUNK_EMAILS:
        return False
    # Skip image file extensions mistakenly caught by regex
    if email.endswith((".png", ".jpg", ".gif", ".svg", ".webp", ".jpeg", ".ico")):
        return False
    # Skip sentry/tracking/technical emails
    for domain in JUNK_EMAIL_DOMAINS:
        if domain in email:
            return False
    # Skip very long hashes (uuid@domain)
    local_part = email.split("@")[0]
    if len(local_part) > 30 and not any(c.isalpha() and c.islower() for c in local_part[:5]):
        return False
    return True
