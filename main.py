"""
Lead Generator — find businesses that need websites

Usage:
    py -3 main.py search "restaurants Barcelona" --limit 50
    py -3 main.py search "beauty salon Madrid" --limit 100 --visible
    py -3 main.py report output/leads_2026-03-06.xlsx
"""
import asyncio
import argparse
import csv
import sys
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

from scraper import scrape_google_maps
from analyzer import analyze_leads


OUTPUT_DIR = Path(__file__).parent / "output"
MASTER_FILE = OUTPUT_DIR / "all_leads.xlsx"
OUTPUT_DIR.mkdir(exist_ok=True)


def save_csv(leads: list[dict], filepath: Path):
    """Save leads to CSV"""
    if not leads:
        return
    fields = ["name", "category", "score", "phone", "website", "emails", "address", "rating", "reviews", "issues"]
    with open(filepath, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for lead in sorted(leads, key=lambda x: x.get("score", 0), reverse=True):
            writer.writerow(lead)
    print(f"[+] Saved CSV: {filepath}")


def save_excel(leads: list[dict], filepath: Path):
    """Save leads to styled Excel file"""
    if not leads:
        return

    wb = Workbook()
    ws = wb.active
    ws.title = "Лиды"

    # Headers
    headers = ["Название", "Категория", "Балл", "Телефон", "Сайт", "Email", "Адрес", "Рейтинг", "Отзывы", "Проблемы"]
    keys = ["name", "category", "score", "phone", "website", "emails", "address", "rating", "reviews", "issues"]

    header_font = Font(bold=True, color="FFFFFF", size=11)
    header_fill = PatternFill(start_color="0B2559", end_color="0B2559", fill_type="solid")

    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center")

    # Colors for categories
    hot_fill = PatternFill(start_color="FFE0E0", end_color="FFE0E0", fill_type="solid")
    warm_fill = PatternFill(start_color="FFF3CD", end_color="FFF3CD", fill_type="solid")
    cold_fill = PatternFill(start_color="D4EDDA", end_color="D4EDDA", fill_type="solid")

    hot_font = Font(bold=True, color="CC0000")
    warm_font = Font(bold=True, color="856404")
    cold_font = Font(color="155724")

    # Sort by score descending
    sorted_leads = sorted(leads, key=lambda x: x.get("score", 0), reverse=True)

    cat_labels = {"HOT": "ГОРЯЧИЙ", "WARM": "ТЁПЛЫЙ", "COLD": "ХОЛОДНЫЙ"}

    for row_idx, lead in enumerate(sorted_leads, 2):
        for col_idx, key in enumerate(keys, 1):
            value = lead.get(key, "")
            # Translate category to Russian
            if key == "category" and value in cat_labels:
                value = cat_labels[value]
            cell = ws.cell(row=row_idx, column=col_idx, value=value)

            # Style based on category
            category = lead.get("category", "")
            if category == "HOT":
                cell.fill = hot_fill
                if col_idx == 2:
                    cell.font = hot_font
            elif category == "WARM":
                cell.fill = warm_fill
                if col_idx == 2:
                    cell.font = warm_font
            elif category == "COLD":
                cell.fill = cold_fill
                if col_idx == 2:
                    cell.font = cold_font

    # Auto-width columns
    for col in range(1, len(headers) + 1):
        max_len = len(headers[col - 1])
        for row in range(2, len(sorted_leads) + 2):
            cell_val = str(ws.cell(row=row, column=col).value or "")
            max_len = max(max_len, min(len(cell_val), 50))
        ws.column_dimensions[chr(64 + col) if col < 27 else "A"].width = max_len + 3

    # Specific column widths
    ws.column_dimensions["A"].width = 35  # Название
    ws.column_dimensions["B"].width = 12  # Категория
    ws.column_dimensions["C"].width = 8   # Балл
    ws.column_dimensions["D"].width = 18  # Телефон
    ws.column_dimensions["E"].width = 40  # Сайт
    ws.column_dimensions["F"].width = 35  # Email
    ws.column_dimensions["G"].width = 40  # Адрес
    ws.column_dimensions["H"].width = 10  # Рейтинг
    ws.column_dimensions["I"].width = 10  # Отзывы
    ws.column_dimensions["J"].width = 45  # Проблемы

    # Freeze first row
    ws.freeze_panes = "A2"

    # Add summary sheet
    ws2 = wb.create_sheet("Сводка")
    ws2.cell(row=1, column=1, value="Категория").font = Font(bold=True)
    ws2.cell(row=1, column=2, value="Кол-во").font = Font(bold=True)
    ws2.cell(row=1, column=3, value="С Email").font = Font(bold=True)
    ws2.cell(row=1, column=4, value="С телефоном").font = Font(bold=True)

    cat_labels = {"HOT": "ГОРЯЧИЙ", "WARM": "ТЁПЛЫЙ", "COLD": "ХОЛОДНЫЙ"}
    for i, cat in enumerate(["HOT", "WARM", "COLD"], 2):
        cat_leads = [l for l in sorted_leads if l.get("category") == cat]
        with_email = [l for l in cat_leads if l.get("emails")]
        with_phone = [l for l in cat_leads if l.get("phone")]
        ws2.cell(row=i, column=1, value=cat_labels[cat])
        ws2.cell(row=i, column=2, value=len(cat_leads))
        ws2.cell(row=i, column=3, value=len(with_email))
        ws2.cell(row=i, column=4, value=len(with_phone))

    ws2.cell(row=5, column=1, value="ИТОГО").font = Font(bold=True)
    ws2.cell(row=5, column=2, value=len(sorted_leads)).font = Font(bold=True)

    ws2.column_dimensions["A"].width = 14
    ws2.column_dimensions["B"].width = 10
    ws2.column_dimensions["C"].width = 12
    ws2.column_dimensions["D"].width = 14

    wb.save(filepath)
    print(f"[+] Saved Excel: {filepath}")


def append_to_master(leads: list[dict], query: str = "") -> tuple[int, int]:
    """
    Append leads to master file (all_leads.xlsx).
    Deduplicates by business name.
    Returns (new_count, total_count).
    """
    MASTER_FILE.parent.mkdir(exist_ok=True)
    keys = ["name", "category", "score", "phone", "website", "emails", "address", "rating", "reviews", "issues", "query"]

    # Map Russian headers back to internal keys
    _header_to_key = {
        "Название": "name", "Категория": "category", "Балл": "score",
        "Телефон": "phone", "Сайт": "website", "Email": "emails",
        "Адрес": "address", "Рейтинг": "rating", "Отзывы": "reviews",
        "Проблемы": "issues", "Запрос": "query",
        # Old English headers (backward compat)
        "Name": "name", "Category": "category", "Score": "score",
        "Phone": "phone", "Website": "website", "Emails": "emails",
        "Address": "address", "Rating": "rating", "Reviews": "reviews",
        "Issues": "issues", "Query": "query",
    }

    # Load existing data
    existing = {}
    if MASTER_FILE.exists():
        try:
            wb = load_workbook(MASTER_FILE)
            ws = wb.active
            raw_headers = [cell.value for cell in ws[1]]
            _cat_to_internal = {"ГОРЯЧИЙ": "HOT", "ТЁПЛЫЙ": "WARM", "ХОЛОДНЫЙ": "COLD"}
            mapped_headers = [_header_to_key.get(h, h) for h in raw_headers]
            for row in ws.iter_rows(min_row=2, values_only=True):
                row_dict = dict(zip(mapped_headers, row))
                # Map Russian categories back to internal
                cat = str(row_dict.get("category", ""))
                if cat in _cat_to_internal:
                    row_dict["category"] = _cat_to_internal[cat]
                name = row_dict.get("name", "")
                if name:
                    existing[name.strip().lower()] = row_dict
            wb.close()
        except Exception:
            existing = {}

    # Add new leads or update existing with better analysis
    new_count = 0
    for lead in leads:
        name_key = lead.get("name", "").strip().lower()
        if not name_key:
            continue
        lead_copy = {k: lead.get(k, "") for k in keys}
        lead_copy["query"] = query
        if name_key not in existing:
            existing[name_key] = lead_copy
            new_count += 1
        else:
            # Update if new analysis has real results (not error)
            old_issues = str(existing[name_key].get("issues", ""))
            new_issues = str(lead.get("issues", ""))
            old_is_stale = any(s in old_issues for s in ["Could not analyze", "Analysis error", "Ошибка анализа"])
            new_is_real = "Ошибка анализа" not in new_issues and "Analysis error" not in new_issues
            if old_is_stale and new_is_real:
                existing[name_key] = lead_copy

    # Rebuild Excel with all data
    all_leads = list(existing.values())
    if not all_leads:
        return 0, 0

    wb = Workbook()
    ws = wb.active
    ws.title = "Все лиды"

    # Headers
    headers = ["Название", "Категория", "Балл", "Телефон", "Сайт", "Email", "Адрес", "Рейтинг", "Отзывы", "Проблемы", "Запрос"]
    header_font = Font(bold=True, color="FFFFFF", size=11)
    header_fill = PatternFill(start_color="0B2559", end_color="0B2559", fill_type="solid")

    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center")

    # Colors
    hot_fill = PatternFill(start_color="FFE0E0", end_color="FFE0E0", fill_type="solid")
    warm_fill = PatternFill(start_color="FFF3CD", end_color="FFF3CD", fill_type="solid")
    cold_fill = PatternFill(start_color="D4EDDA", end_color="D4EDDA", fill_type="solid")

    # Sort by score descending
    sorted_leads = sorted(all_leads, key=lambda x: int(x.get("score", 0) or 0), reverse=True)

    cat_labels = {"HOT": "ГОРЯЧИЙ", "WARM": "ТЁПЛЫЙ", "COLD": "ХОЛОДНЫЙ"}

    for row_idx, lead in enumerate(sorted_leads, 2):
        for col_idx, key in enumerate(keys, 1):
            value = lead.get(key, "")
            if key == "category" and value in cat_labels:
                value = cat_labels[value]
            cell = ws.cell(row=row_idx, column=col_idx, value=value)

            category = str(lead.get("category", ""))
            if category == "HOT":
                cell.fill = hot_fill
            elif category == "WARM":
                cell.fill = warm_fill
            elif category == "COLD":
                cell.fill = cold_fill

    # Column widths
    widths = {"A": 35, "B": 12, "C": 8, "D": 18, "E": 40, "F": 35, "G": 40, "H": 10, "I": 10, "J": 45, "K": 25}
    for col, w in widths.items():
        ws.column_dimensions[col].width = w

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:K{len(sorted_leads) + 1}"

    # Summary sheet
    for name in ["Summary", "Сводка"]:
        if name in wb.sheetnames:
            del wb[name]
    ws2 = wb.create_sheet("Сводка")
    ws2.cell(row=1, column=1, value="Категория").font = Font(bold=True)
    ws2.cell(row=1, column=2, value="Кол-во").font = Font(bold=True)
    ws2.cell(row=1, column=3, value="С Email").font = Font(bold=True)
    ws2.cell(row=1, column=4, value="С телефоном").font = Font(bold=True)

    cat_labels = {"HOT": "ГОРЯЧИЙ", "WARM": "ТЁПЛЫЙ", "COLD": "ХОЛОДНЫЙ"}
    for i, cat in enumerate(["HOT", "WARM", "COLD"], 2):
        cat_leads = [l for l in sorted_leads if l.get("category") == cat]
        with_email = [l for l in cat_leads if l.get("emails")]
        with_phone = [l for l in cat_leads if l.get("phone")]
        ws2.cell(row=i, column=1, value=cat_labels[cat])
        ws2.cell(row=i, column=2, value=len(cat_leads))
        ws2.cell(row=i, column=3, value=len(with_email))
        ws2.cell(row=i, column=4, value=len(with_phone))

    ws2.cell(row=5, column=1, value="ИТОГО").font = Font(bold=True)
    ws2.cell(row=5, column=2, value=len(sorted_leads)).font = Font(bold=True)

    try:
        wb.save(MASTER_FILE)
    except PermissionError:
        # File is open in Excel — save to temp and notify
        temp_path = MASTER_FILE.with_name("all_leads_NEW.xlsx")
        wb.save(temp_path)
        print(f"[!] all_leads.xlsx is open! Saved to: {temp_path.name}")
        print(f"[!] Close Excel and re-run, or rename the file manually")
        return new_count, len(sorted_leads)

    return new_count, len(sorted_leads)


def safe_print(text: str):
    """Print with fallback for encoding issues (cp1251 terminal)"""
    try:
        print(text)
    except UnicodeEncodeError:
        print(text.encode("ascii", errors="replace").decode("ascii"))


def print_summary(leads: list[dict]):
    """Print a quick summary to console"""
    hot = [l for l in leads if l.get("category") == "HOT"]
    warm = [l for l in leads if l.get("category") == "WARM"]
    cold = [l for l in leads if l.get("category") == "COLD"]
    with_email = [l for l in leads if l.get("emails")]
    with_phone = [l for l in leads if l.get("phone")]

    safe_print("\n" + "=" * 60)
    safe_print("  RESULTS SUMMARY")
    safe_print("=" * 60)
    safe_print(f"  Total businesses:  {len(leads)}")
    safe_print(f"  HOT (need site):   {len(hot)}")
    safe_print(f"  WARM (weak site):  {len(warm)}")
    safe_print(f"  COLD (good site):  {len(cold)}")
    safe_print(f"  With email:        {len(with_email)}")
    safe_print(f"  With phone:        {len(with_phone)}")
    safe_print("=" * 60)

    if hot:
        safe_print("\n  TOP HOT LEADS:")
        for lead in hot[:10]:
            email_flag = " [email]" if lead.get("emails") else ""
            safe_print(f"    {lead['score']:3d}  {lead['name'][:40]:<40}  {lead.get('phone', '')}{email_flag}")

    safe_print("")


async def main():
    parser = argparse.ArgumentParser(description="Lead Generator - find businesses that need websites")
    subparsers = parser.add_subparsers(dest="command")

    # Search command
    search_p = subparsers.add_parser("search", help="Search and analyze businesses")
    search_p.add_argument("query", help='Search query, e.g. "restaurants Barcelona"')
    search_p.add_argument("--limit", type=int, default=50, help="Max results (default: 50)")
    search_p.add_argument("--visible", action="store_true", help="Show browser window")
    search_p.add_argument("--no-analyze", action="store_true", help="Skip website analysis")

    # Report command
    report_p = subparsers.add_parser("report", help="Show summary of existing report")
    report_p.add_argument("file", help="Path to CSV or Excel file")

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return

    if args.command == "search":
        # Step 1: Scrape Google Maps
        print(f"\n{'='*60}")
        print(f"  LEAD GENERATOR")
        print(f"  Query: {args.query}")
        print(f"  Limit: {args.limit}")
        print(f"{'='*60}\n")

        leads = await scrape_google_maps(
            args.query,
            limit=args.limit,
            headless=not args.visible,
        )

        if not leads:
            print("[!] No businesses found. Try a different query.")
            return

        # Step 2: Analyze websites
        if not args.no_analyze:
            print(f"\n[*] Analyzing {len(leads)} websites...")
            leads = await analyze_leads(leads)

        # Step 3: Save results
        timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M")
        safe_query = args.query.replace(" ", "_")[:30]
        base_name = f"leads_{safe_query}_{timestamp}"

        csv_path = OUTPUT_DIR / f"{base_name}.csv"
        xlsx_path = OUTPUT_DIR / f"{base_name}.xlsx"

        save_csv(leads, csv_path)
        save_excel(leads, xlsx_path)

        # Step 4: Summary
        print_summary(leads)

    elif args.command == "report":
        # Read and display existing file
        filepath = Path(args.file)
        if not filepath.exists():
            print(f"[!] File not found: {filepath}")
            return

        if filepath.suffix == ".csv":
            import csv as csv_mod
            with open(filepath, encoding="utf-8-sig") as f:
                reader = csv_mod.DictReader(f)
                leads = list(reader)
                # Convert score to int
                for l in leads:
                    l["score"] = int(l.get("score", 0))
                print_summary(leads)
        else:
            print("[!] Only CSV report view is supported")


if __name__ == "__main__":
    asyncio.run(main())
