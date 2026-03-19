# Lead Generator

![Preview](preview.png)

> Scrape businesses from Google Maps, analyze their websites, score lead quality, and export results to CSV/Excel.

## Features

| Feature | Details |
|---------|---------|
| **Google Maps Scraping** | Search any business type in any city, extract name, phone, address, rating, website |
| **Website Analysis** | Check HTTPS, mobile responsiveness, load speed, social links, detect site builders |
| **Lead Scoring** | Automatic scoring: no website = hot lead, Wix/Tilda = warm lead, good site = cold |
| **Export** | CSV and Excel with color-coded rows by lead temperature |
| **GUI** | Tkinter desktop app with country/city/business type dropdowns |
| **CLI** | Command-line interface for scripting and automation |
| **WhatsApp Outreach** | Check phone numbers for WhatsApp, send personalized messages |
| **Portable Build** | One-click `.bat` launcher with embedded Python + Chromium |

## How It Works

```
Google Maps Search → Scrape Businesses → Analyze Websites → Score Leads → Export
       ↓                    ↓                   ↓                ↓           ↓
  Playwright          Name, Phone,        HTTPS, Speed,     Hot/Warm/    CSV/XLSX
  automation          Address, URL        Mobile, Builder    Cold score
```

## Lead Scoring System

| Criteria | Score | Logic |
|----------|-------|-------|
| No website | +50 | Best lead — needs a website |
| Site builder (Wix, Tilda, etc.) | +20 | Has site but it's basic |
| No HTTPS | +15 | Security issue |
| Not mobile-friendly | +15 | Losing mobile users |
| Slow loading | +10 | Poor user experience |
| No social links | +5 | Missing online presence |
| Good website | -50 | Skip — already covered |

**Categories:** Hot (70+), Warm (40-69), Cold (<40)

## Tech Stack

- **Playwright** — browser automation for Google Maps scraping
- **aiohttp + BeautifulSoup** — async website analysis
- **openpyxl** — Excel export with formatting
- **Tkinter** — cross-platform desktop GUI
- **asyncio** — concurrent website checks

## Project Structure

```
lead-generator/
├── gui.py            # Tkinter GUI application
├── main.py           # CLI entry point, export logic
├── scraper.py        # Google Maps scraper (Playwright)
├── analyzer.py       # Website quality analyzer
├── messenger.py      # WhatsApp outreach module
├── config.py         # Scoring weights, templates, settings
├── build.py          # Portable build script (Python + Chromium)
├── create_icon.py    # App icon generator
└── requirements.txt  # Python dependencies
```

## Usage

### GUI
```bash
python gui.py
```

### CLI
```bash
# Search and analyze
python main.py search "beauty salon Barcelona" --limit 50

# Export results
python main.py export --format xlsx
```

### Portable Build
```bash
python build.py
# Creates dist/LeadGenerator/ with START.bat — just click to run
```

## Technologies

`Python` `Playwright` `asyncio` `aiohttp` `BeautifulSoup` `openpyxl` `Tkinter`

## Author

**Vadim Elson** — [Portfolio](https://vadikelson-droid.github.io/vadim-portfolio/) | [Telegram](https://t.me/lord_elson_05)
