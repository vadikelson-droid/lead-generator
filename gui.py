"""Lead Generator GUI — search + WhatsApp outreach"""
import tkinter as tk
from tkinter import ttk, messagebox
import threading
import asyncio
import os
import subprocess
import json
from datetime import datetime
from pathlib import Path

from scraper import scrape_google_maps
from analyzer import analyze_leads
from main import save_csv, save_excel, print_summary, append_to_master, MASTER_FILE
from messenger import send_whatsapp_messages, check_whatsapp_numbers, normalize_phone
from config import WA_TEMPLATES, WA_DELAY_MIN, WA_DELAY_MAX, WA_DAILY_LIMIT

OUTPUT_DIR = Path(__file__).parent / "output"
OUTPUT_DIR.mkdir(exist_ok=True)
SENT_FILE = OUTPUT_DIR / "sent_phones.json"
CHECKED_FILE = OUTPUT_DIR / "checked_phones.json"


def _load_sent() -> set:
    if SENT_FILE.exists():
        try:
            return set(json.loads(SENT_FILE.read_text(encoding="utf-8")))
        except Exception:
            pass
    return set()


def _save_sent(phones: set):
    SENT_FILE.write_text(json.dumps(list(phones), ensure_ascii=False), encoding="utf-8")


def _load_checked() -> dict:
    """Load checked phones: {phone: True/False (has_whatsapp)}"""
    if CHECKED_FILE.exists():
        try:
            return json.loads(CHECKED_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def _save_checked(phones: dict):
    CHECKED_FILE.write_text(json.dumps(phones, ensure_ascii=False), encoding="utf-8")


class LeadGeneratorApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Lead Generator")
        self.root.geometry("900x750")
        self.root.configure(bg="#0B2559")
        self.root.resizable(True, True)

        # App icon
        icon_path = Path(__file__).parent / "app.ico"
        if icon_path.exists():
            try:
                self.root.iconbitmap(str(icon_path))
            except Exception:
                pass

        self.running = False
        self.sending = False
        self.thread = None
        self.leads = []
        self.total_master = self._count_master()
        self.sent_phones = _load_sent()
        self.checked_phones = _load_checked()  # {phone: True/False}

        self._build_ui()

    def _build_ui(self):
        bg = "#0B2559"
        fg = "#F5F5FA"
        gold = "#BF8A1E"
        dark = "#071B42"

        # Title
        tk.Label(
            self.root, text="Lead Generator", font=("Segoe UI", 22, "bold"),
            bg=bg, fg=gold
        ).pack(pady=(12, 2))

        # Tabs
        style = ttk.Style()
        style.theme_use("default")
        style.configure("TNotebook", background=bg, borderwidth=0)
        style.configure("TNotebook.Tab", background=dark, foreground=fg,
                         padding=[15, 6], font=("Segoe UI", 11, "bold"))
        style.map("TNotebook.Tab",
                   background=[("selected", bg)],
                   foreground=[("selected", gold)])

        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill="both", expand=True, padx=10, pady=5)

        # Tab 1: Search
        self.search_tab = tk.Frame(self.notebook, bg=bg)
        self.notebook.add(self.search_tab, text="  Поиск  ")
        self._build_search_tab(self.search_tab)

        # Tab 2: Messaging
        self.msg_tab = tk.Frame(self.notebook, bg=bg)
        self.notebook.add(self.msg_tab, text="  Рассылка  ")
        self._build_msg_tab(self.msg_tab)

    # ─────── SEARCH TAB ───────

    def _build_search_tab(self, parent):
        bg = "#0B2559"
        fg = "#F5F5FA"
        gold = "#BF8A1E"
        dark = "#071B42"
        gray = "#8C96AF"

        # Input frame
        input_frame = tk.Frame(parent, bg=bg)
        input_frame.pack(pady=10, padx=20, fill="x")

        # Country
        tk.Label(input_frame, text="Country:", font=("Segoe UI", 10),
                 bg=bg, fg=fg).grid(row=0, column=0, sticky="w", pady=4)

        country_frame = tk.Frame(input_frame, bg=bg)
        country_frame.grid(row=0, column=1, padx=(10, 0), pady=4, sticky="ew")

        self.country_var = tk.StringVar(value="Spain")
        countries = [
            "Spain", "France", "Germany", "Italy", "Portugal",
            "Netherlands", "Belgium", "UK", "Poland", "Czech Republic",
            "Austria", "Switzerland", "Sweden", "Norway", "Denmark",
            "USA", "Canada", "Mexico", "Brazil", "Argentina",
            "Ukraine", "Turkey", "Greece", "Croatia", "Romania",
        ]
        country_combo = ttk.Combobox(
            country_frame, textvariable=self.country_var, values=countries,
            font=("Segoe UI", 10), width=18, state="readonly"
        )
        country_combo.pack(side="left")
        country_combo.bind("<<ComboboxSelected>>", self._on_country_change)

        # City
        tk.Label(country_frame, text="  City / Region:", font=("Segoe UI", 10),
                 bg=bg, fg=fg).pack(side="left", padx=(10, 5))

        self.city_var = tk.StringVar(value="Barcelona")
        self.cities = {
            "Spain": ["Barcelona", "Madrid", "Valencia", "Sevilla", "Malaga", "Bilbao", "Alicante", "Zaragoza", "Palma de Mallorca", "Granada", "Lloret de Mar", "Tarragona", "Girona"],
            "France": ["Paris", "Marseille", "Lyon", "Toulouse", "Nice", "Nantes", "Strasbourg", "Montpellier", "Bordeaux", "Lille"],
            "Germany": ["Berlin", "Munich", "Hamburg", "Frankfurt", "Cologne", "Stuttgart", "Dusseldorf", "Dresden", "Leipzig", "Hannover"],
            "Italy": ["Rome", "Milan", "Naples", "Turin", "Florence", "Bologna", "Venice", "Genoa", "Palermo", "Verona"],
            "Portugal": ["Lisbon", "Porto", "Faro", "Braga", "Coimbra", "Funchal"],
            "Netherlands": ["Amsterdam", "Rotterdam", "The Hague", "Utrecht", "Eindhoven", "Groningen"],
            "Belgium": ["Brussels", "Antwerp", "Ghent", "Bruges", "Liege", "Leuven"],
            "UK": ["London", "Manchester", "Birmingham", "Edinburgh", "Glasgow", "Liverpool", "Bristol", "Leeds", "Oxford", "Cambridge"],
            "Poland": ["Warsaw", "Krakow", "Wroclaw", "Gdansk", "Poznan", "Lodz", "Katowice"],
            "Czech Republic": ["Prague", "Brno", "Ostrava", "Plzen", "Liberec"],
            "Austria": ["Vienna", "Salzburg", "Graz", "Innsbruck", "Linz"],
            "Switzerland": ["Zurich", "Geneva", "Basel", "Bern", "Lausanne"],
            "Sweden": ["Stockholm", "Gothenburg", "Malmo", "Uppsala"],
            "Norway": ["Oslo", "Bergen", "Trondheim", "Stavanger"],
            "Denmark": ["Copenhagen", "Aarhus", "Odense", "Aalborg"],
            "USA": ["New York", "Los Angeles", "Chicago", "Miami", "San Francisco", "Houston", "Boston", "Seattle", "Denver", "Austin"],
            "Canada": ["Toronto", "Vancouver", "Montreal", "Calgary", "Ottawa"],
            "Mexico": ["Mexico City", "Cancun", "Guadalajara", "Monterrey", "Playa del Carmen"],
            "Brazil": ["Sao Paulo", "Rio de Janeiro", "Brasilia", "Salvador", "Curitiba"],
            "Argentina": ["Buenos Aires", "Cordoba", "Rosario", "Mendoza"],
            "Ukraine": ["Kyiv", "Lviv", "Odesa", "Kharkiv", "Dnipro"],
            "Turkey": ["Istanbul", "Ankara", "Antalya", "Izmir", "Bodrum"],
            "Greece": ["Athens", "Thessaloniki", "Heraklion", "Rhodes", "Corfu"],
            "Croatia": ["Zagreb", "Split", "Dubrovnik", "Rijeka"],
            "Romania": ["Bucharest", "Cluj-Napoca", "Timisoara", "Iasi", "Brasov"],
        }
        self.city_combo = ttk.Combobox(
            country_frame, textvariable=self.city_var,
            values=self.cities.get("Spain", []),
            font=("Segoe UI", 10), width=20
        )
        self.city_combo.pack(side="left")

        # Business type
        tk.Label(input_frame, text="Business type:", font=("Segoe UI", 10),
                 bg=bg, fg=fg).grid(row=1, column=0, sticky="w", pady=4)

        type_frame = tk.Frame(input_frame, bg=bg)
        type_frame.grid(row=1, column=1, padx=(10, 0), pady=4, sticky="ew")

        self.biz_type_var = tk.StringVar(value="beauty salon")
        biz_types = [
            "beauty salon", "restaurant", "hair salon", "nail salon",
            "barbershop", "dental clinic", "fitness club", "yoga studio",
            "spa", "tattoo studio", "pet grooming", "car wash",
            "cafe", "bakery", "flower shop", "photography studio",
            "real estate agency", "law firm", "accounting firm",
            "auto repair", "cleaning service", "plumber",
            "electrician", "construction company", "hotel",
        ]
        biz_combo = ttk.Combobox(
            type_frame, textvariable=self.biz_type_var, values=biz_types,
            font=("Segoe UI", 10), width=22
        )
        biz_combo.pack(side="left")

        # Query preview
        tk.Label(type_frame, text="  Query:", font=("Segoe UI", 10),
                 bg=bg, fg=gray).pack(side="left", padx=(15, 5))
        self.query_preview_var = tk.StringVar()
        tk.Label(
            type_frame, textvariable=self.query_preview_var,
            font=("Segoe UI", 10, "italic"), bg=bg, fg=gold
        ).pack(side="left")

        for var in (self.country_var, self.city_var, self.biz_type_var):
            var.trace_add("write", self._update_query_preview)
        self._update_query_preview()

        # Limit
        tk.Label(input_frame, text="Limit:", font=("Segoe UI", 10),
                 bg=bg, fg=fg).grid(row=2, column=0, sticky="w", pady=4)
        limit_frame = tk.Frame(input_frame, bg=bg)
        limit_frame.grid(row=2, column=1, sticky="w", padx=(10, 0), pady=4)

        self.limit_var = tk.IntVar(value=50)
        for val in [20, 50, 100, 200]:
            tk.Radiobutton(
                limit_frame, text=str(val), variable=self.limit_var, value=val,
                font=("Segoe UI", 10), bg=bg, fg=fg, selectcolor=dark,
                activebackground=bg, activeforeground=gold
            ).pack(side="left", padx=5)

        # Show browser
        self.visible_var = tk.BooleanVar(value=False)
        tk.Checkbutton(
            input_frame, text="Show browser", variable=self.visible_var,
            font=("Segoe UI", 10), bg=bg, fg=fg, selectcolor=dark,
            activebackground=bg, activeforeground=gold
        ).grid(row=3, column=1, sticky="w", padx=(10, 0), pady=4)

        input_frame.columnconfigure(1, weight=1)

        # Buttons
        btn_frame = tk.Frame(parent, bg=bg)
        btn_frame.pack(pady=8)

        self.start_btn = tk.Button(
            btn_frame, text="START", font=("Segoe UI", 13, "bold"),
            bg="#28a745", fg="white", width=14, height=1, relief="flat",
            cursor="hand2", command=self.start
        )
        self.start_btn.pack(side="left", padx=8)

        self.stop_btn = tk.Button(
            btn_frame, text="STOP", font=("Segoe UI", 13, "bold"),
            bg="#dc3545", fg="white", width=14, height=1, relief="flat",
            cursor="hand2", command=self.stop, state="disabled"
        )
        self.stop_btn.pack(side="left", padx=8)

        self.folder_btn = tk.Button(
            btn_frame, text="Open Results", font=("Segoe UI", 10),
            bg=dark, fg=gold, width=12, relief="flat",
            cursor="hand2", command=self.open_folder
        )
        self.folder_btn.pack(side="left", padx=8)

        # Progress
        self.progress_var = tk.StringVar(value="Ready")
        tk.Label(
            parent, textvariable=self.progress_var, font=("Segoe UI", 10, "bold"),
            bg=bg, fg=gold
        ).pack(pady=(3, 0))

        self.progress_bar = ttk.Progressbar(parent, mode="indeterminate", length=400)
        self.progress_bar.pack(pady=3)

        # Stats
        stats_frame = tk.Frame(parent, bg=dark, bd=1, relief="solid")
        stats_frame.pack(pady=5, padx=20, fill="x")

        self.stats_labels = {}
        stats_data = [
            ("total", "This search:"),
            ("hot", "HOT:"),
            ("warm", "WARM:"),
            ("cold", "COLD:"),
            ("email", "With email:"),
            ("phone", "With phone:"),
            ("master", "TOTAL IN DB:"),
        ]
        for i, (key, label) in enumerate(stats_data):
            row = i // 4
            col = (i % 4) * 2
            tk.Label(stats_frame, text=label, font=("Segoe UI", 9),
                     bg=dark, fg=gray).grid(row=row, column=col, sticky="w", padx=(10, 3), pady=3)
            val_label = tk.Label(stats_frame, text="0", font=("Segoe UI", 11, "bold"),
                                 bg=dark, fg=fg)
            val_label.grid(row=row, column=col + 1, sticky="w", padx=(0, 12), pady=3)
            self.stats_labels[key] = val_label

        # Master count in gold
        self.stats_labels["master"].config(fg=gold, text=str(self.total_master))

        # Log
        log_frame = tk.Frame(parent, bg=bg)
        log_frame.pack(pady=3, padx=20, fill="both", expand=True)

        self.log_text = tk.Text(
            log_frame, height=8, bg=dark, fg=fg, font=("Consolas", 9),
            relief="flat", bd=5, insertbackground=fg, wrap="word"
        )
        scrollbar = tk.Scrollbar(log_frame, command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.log_text.pack(fill="both", expand=True)

    # ─────── MESSAGING TAB ───────

    def _build_msg_tab(self, parent):
        bg = "#0B2559"
        fg = "#F5F5FA"
        gold = "#BF8A1E"
        dark = "#071B42"
        gray = "#8C96AF"

        self.verified_leads = []  # leads that passed WhatsApp check

        # Top info
        info_frame = tk.Frame(parent, bg=bg)
        info_frame.pack(fill="x", padx=20, pady=(10, 5))

        tk.Label(info_frame, text="WhatsApp Рассылка", font=("Segoe UI", 14, "bold"),
                 bg=bg, fg=gold).pack(anchor="w")
        tk.Label(info_frame, text="Шаг 1: Проверить номера  |  Шаг 2: Отправить сообщения",
                 font=("Segoe UI", 9), bg=bg, fg=gray).pack(anchor="w")

        # Template selector + editor
        tpl_frame = tk.Frame(parent, bg=bg)
        tpl_frame.pack(fill="x", padx=20, pady=5)

        # Category tabs for templates
        tpl_notebook = ttk.Notebook(tpl_frame)
        tpl_notebook.pack(fill="both", expand=True)

        self.template_texts = {}
        cat_info = [
            ("HOT", "ГОРЯЧИЙ (нет сайта)", "#FFE0E0"),
            ("WARM", "ТЁПЛЫЙ (слабый сайт)", "#FFF3CD"),
            ("COLD", "ХОЛОДНЫЙ (есть сайт)", "#D4EDDA"),
        ]

        for cat, label, color in cat_info:
            frame = tk.Frame(tpl_notebook, bg=dark)
            tpl_notebook.add(frame, text=f"  {label}  ")

            text_widget = tk.Text(
                frame, height=6, bg=dark, fg=fg, font=("Consolas", 10),
                relief="flat", bd=5, insertbackground=fg, wrap="word",
                selectbackground="#BF8A1E", selectforeground="white",
            )
            text_widget.pack(fill="both", expand=True, padx=5, pady=5)
            text_widget.insert("1.0", WA_TEMPLATES.get(cat, ""))
            self._bind_clipboard(text_widget)
            self.template_texts[cat] = text_widget

        # Controls row
        ctrl_frame = tk.Frame(parent, bg=bg)
        ctrl_frame.pack(fill="x", padx=20, pady=5)

        # Category checkboxes
        cat_check_frame = tk.Frame(ctrl_frame, bg=bg)
        cat_check_frame.pack(side="left")

        tk.Label(cat_check_frame, text="Категории:", font=("Segoe UI", 10),
                 bg=bg, fg=fg).pack(side="left", padx=(0, 8))

        self.send_hot_var = tk.BooleanVar(value=True)
        self.send_warm_var = tk.BooleanVar(value=False)
        self.send_cold_var = tk.BooleanVar(value=False)

        for text, var, color in [
            ("HOT", self.send_hot_var, "#ff6b6b"),
            ("WARM", self.send_warm_var, "#ffc107"),
            ("COLD", self.send_cold_var, "#28a745"),
        ]:
            tk.Checkbutton(
                cat_check_frame, text=text, variable=var,
                font=("Segoe UI", 10, "bold"), bg=bg, fg=color,
                selectcolor=dark, activebackground=bg
            ).pack(side="left", padx=4)

        # Delay + limit
        delay_frame = tk.Frame(ctrl_frame, bg=bg)
        delay_frame.pack(side="left", padx=(20, 0))

        tk.Label(delay_frame, text="Задержка:", font=("Segoe UI", 10),
                 bg=bg, fg=fg).pack(side="left", padx=(0, 5))

        self.delay_min_var = tk.IntVar(value=WA_DELAY_MIN)
        self.delay_max_var = tk.IntVar(value=WA_DELAY_MAX)

        tk.Spinbox(delay_frame, from_=10, to=300, textvariable=self.delay_min_var,
                    width=4, font=("Segoe UI", 10)).pack(side="left")
        tk.Label(delay_frame, text="-", bg=bg, fg=fg, font=("Segoe UI", 10)).pack(side="left")
        tk.Spinbox(delay_frame, from_=10, to=300, textvariable=self.delay_max_var,
                    width=4, font=("Segoe UI", 10)).pack(side="left")
        tk.Label(delay_frame, text="сек", bg=bg, fg=fg, font=("Segoe UI", 10)).pack(side="left", padx=(3, 0))

        self.daily_limit_var = tk.IntVar(value=WA_DAILY_LIMIT)

        # Buttons: CHECK → SEND → STOP
        msg_btn_frame = tk.Frame(parent, bg=bg)
        msg_btn_frame.pack(pady=6)

        self.check_btn = tk.Button(
            msg_btn_frame, text="1. ПРОВЕРИТЬ НОМЕРА", font=("Segoe UI", 12, "bold"),
            bg="#17a2b8", fg="white", width=20, height=1, relief="flat",
            cursor="hand2", command=self.start_checking
        )
        self.check_btn.pack(side="left", padx=6)

        self.send_btn = tk.Button(
            msg_btn_frame, text="2. ОТПРАВИТЬ", font=("Segoe UI", 12, "bold"),
            bg="#28a745", fg="white", width=16, height=1, relief="flat",
            cursor="hand2", command=self.start_sending, state="disabled"
        )
        self.send_btn.pack(side="left", padx=6)

        self.send_stop_btn = tk.Button(
            msg_btn_frame, text="СТОП", font=("Segoe UI", 12, "bold"),
            bg="#dc3545", fg="white", width=10, height=1, relief="flat",
            cursor="hand2", command=self.stop_sending, state="disabled"
        )
        self.send_stop_btn.pack(side="left", padx=6)

        # Stats
        send_stats_frame = tk.Frame(parent, bg=dark, bd=1, relief="solid")
        send_stats_frame.pack(padx=20, pady=4, fill="x")

        self.send_stats = {}
        for i, (key, label) in enumerate([
            ("checked", "Проверено:"), ("whatsapp", "Есть WhatsApp:"),
            ("sent", "Отправлено:"), ("errors", "Ошибки:"),
        ]):
            tk.Label(send_stats_frame, text=label, font=("Segoe UI", 9),
                     bg=dark, fg=gray).grid(row=0, column=i*2, sticky="w", padx=(10, 3), pady=5)
            lbl = tk.Label(send_stats_frame, text="0", font=("Segoe UI", 11, "bold"),
                           bg=dark, fg=fg)
            lbl.grid(row=0, column=i*2+1, sticky="w", padx=(0, 15), pady=5)
            self.send_stats[key] = lbl

        # Verified leads table
        table_frame = tk.Frame(parent, bg=bg)
        table_frame.pack(pady=3, padx=20, fill="both", expand=True)

        cols = ("name", "phone", "cat", "status")
        self.leads_tree = ttk.Treeview(table_frame, columns=cols, show="headings", height=6)
        self.leads_tree.heading("name", text="Название")
        self.leads_tree.heading("phone", text="Телефон")
        self.leads_tree.heading("cat", text="Категория")
        self.leads_tree.heading("status", text="Статус")
        self.leads_tree.column("name", width=200)
        self.leads_tree.column("phone", width=120)
        self.leads_tree.column("cat", width=80)
        self.leads_tree.column("status", width=100)

        tree_scroll = tk.Scrollbar(table_frame, command=self.leads_tree.yview)
        self.leads_tree.configure(yscrollcommand=tree_scroll.set)
        tree_scroll.pack(side="right", fill="y")
        self.leads_tree.pack(fill="both", expand=True)

        # Style treeview
        style = ttk.Style()
        style.configure("Treeview", background=dark, foreground=fg, fieldbackground=dark,
                         font=("Segoe UI", 9), rowheight=22)
        style.configure("Treeview.Heading", background="#0B2559", foreground="#BF8A1E",
                         font=("Segoe UI", 9, "bold"))

        # Send log
        send_log_frame = tk.Frame(parent, bg=bg)
        send_log_frame.pack(pady=3, padx=20, fill="both", expand=True)

        self.send_log_text = tk.Text(
            send_log_frame, height=4, bg=dark, fg=fg, font=("Consolas", 9),
            relief="flat", bd=5, insertbackground=fg, wrap="word"
        )
        scrollbar2 = tk.Scrollbar(send_log_frame, command=self.send_log_text.yview)
        self.send_log_text.configure(yscrollcommand=scrollbar2.set)
        scrollbar2.pack(side="right", fill="y")
        self.send_log_text.pack(fill="both", expand=True)

    # ─────── CLIPBOARD ───────

    def _bind_clipboard(self, widget):
        """Enable Ctrl+C/V/A/X for Text widgets (works with any keyboard layout)"""
        def select_all(e):
            widget.tag_add("sel", "1.0", "end")
            return "break"

        def paste(e):
            try:
                text = widget.clipboard_get()
                if widget.tag_ranges("sel"):
                    widget.delete("sel.first", "sel.last")
                widget.insert("insert", text)
            except tk.TclError:
                pass
            return "break"

        def copy(e):
            try:
                if widget.tag_ranges("sel"):
                    text = widget.get("sel.first", "sel.last")
                    widget.clipboard_clear()
                    widget.clipboard_append(text)
            except tk.TclError:
                pass
            return "break"

        def cut(e):
            copy(e)
            try:
                if widget.tag_ranges("sel"):
                    widget.delete("sel.first", "sel.last")
            except tk.TclError:
                pass
            return "break"

        # Bind by keycode (works with any keyboard layout — EN/RU/UA/ES)
        def on_key(e):
            if e.state & 0x4:  # Ctrl held
                if e.keycode == 65:  # A
                    return select_all(e)
                elif e.keycode == 67:  # C
                    return copy(e)
                elif e.keycode == 86:  # V
                    return paste(e)
                elif e.keycode == 88:  # X
                    return cut(e)

        widget.bind("<Key>", on_key)

    # ─────── HELPERS ───────

    def _count_master(self) -> int:
        if MASTER_FILE.exists():
            try:
                from openpyxl import load_workbook
                wb = load_workbook(MASTER_FILE, read_only=True)
                count = wb.active.max_row - 1
                wb.close()
                return max(0, count)
            except Exception:
                return 0
        return 0

    def _load_master_leads(self) -> list[dict]:
        """Load all leads from master file for messaging"""
        if not MASTER_FILE.exists():
            return []
        try:
            from openpyxl import load_workbook
            wb = load_workbook(MASTER_FILE, read_only=True)
            ws = wb.active
            raw_headers = [cell.value for cell in ws[1]]

            _header_to_key = {
                "Название": "name", "Категория": "category", "Балл": "score",
                "Телефон": "phone", "Сайт": "website", "Email": "emails",
                "Адрес": "address", "Рейтинг": "rating", "Отзывы": "reviews",
                "Проблемы": "issues", "Запрос": "query",
                "Name": "name", "Category": "category", "Score": "score",
                "Phone": "phone", "Website": "website", "Emails": "emails",
                "Address": "address", "Rating": "rating", "Reviews": "reviews",
                "Issues": "issues", "Query": "query",
            }
            _cat_map = {"ГОРЯЧИЙ": "HOT", "ТЁПЛЫЙ": "WARM", "ХОЛОДНЫЙ": "COLD"}

            headers = [_header_to_key.get(h, h) for h in raw_headers]
            leads = []
            for row in ws.iter_rows(min_row=2, values_only=True):
                d = dict(zip(headers, row))
                cat = str(d.get("category", ""))
                if cat in _cat_map:
                    d["category"] = _cat_map[cat]
                if d.get("name"):
                    leads.append(d)
            wb.close()
            return leads
        except Exception:
            return []

    def _on_country_change(self, event=None):
        country = self.country_var.get()
        cities = self.cities.get(country, [])
        self.city_combo["values"] = cities
        if cities:
            self.city_var.set(cities[0])
        else:
            self.city_var.set("")

    def _update_query_preview(self, *args):
        biz = self.biz_type_var.get().strip()
        city = self.city_var.get().strip()
        query = f"{biz} {city}" if city else biz
        self.query_preview_var.set(query)

    def _build_query(self) -> str:
        biz = self.biz_type_var.get().strip()
        city = self.city_var.get().strip()
        return f"{biz} {city}" if city else biz

    def log(self, msg):
        def _do():
            self.log_text.insert("end", msg + "\n")
            self.log_text.see("end")
        self.root.after(0, _do)

    def send_log(self, msg):
        def _do():
            self.send_log_text.insert("end", msg + "\n")
            self.send_log_text.see("end")
        self.root.after(0, _do)

    def update_stats(self):
        def _do():
            leads = self.leads
            hot = sum(1 for l in leads if l.get("category") == "HOT")
            warm = sum(1 for l in leads if l.get("category") == "WARM")
            cold = sum(1 for l in leads if l.get("category") == "COLD")
            with_email = sum(1 for l in leads if l.get("emails"))
            with_phone = sum(1 for l in leads if l.get("phone"))

            self.stats_labels["total"].config(text=str(len(leads)))
            self.stats_labels["hot"].config(text=str(hot), fg="#ff6b6b" if hot else "#F5F5FA")
            self.stats_labels["warm"].config(text=str(warm), fg="#ffc107" if warm else "#F5F5FA")
            self.stats_labels["cold"].config(text=str(cold))
            self.stats_labels["email"].config(text=str(with_email))
            self.stats_labels["phone"].config(text=str(with_phone))
            self.stats_labels["master"].config(text=str(self.total_master), fg="#BF8A1E")
        self.root.after(0, _do)

    def set_progress(self, text):
        self.root.after(0, lambda: self.progress_var.set(text))

    # ─────── SEARCH ───────

    def start(self):
        query = self._build_query()
        if not query:
            messagebox.showwarning("Warning", "Enter a search query")
            return
        self.running = True
        self.leads = []
        self.start_btn.config(state="disabled")
        self.stop_btn.config(state="normal")
        self.progress_bar.start(15)
        self.log_text.delete("1.0", "end")
        if self.total_master > 0:
            self.log(f"[i] Master DB has {self.total_master} leads already")
        self.update_stats()
        self.thread = threading.Thread(target=self._run_search, daemon=True)
        self.thread.start()

    def stop(self):
        self.running = False
        self.set_progress("Stopping...")
        self.log("Stopping... will finish current operation")
        self.stop_btn.config(state="disabled")

    def _run_search(self):
        query = self._build_query()
        limit = self.limit_var.get()
        headless = not self.visible_var.get()
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

        try:
            self.set_progress(f"Scraping Google Maps: {query}...")
            self.log(f"[*] Searching: {query} (limit: {limit})")
            leads = loop.run_until_complete(
                scrape_google_maps(query, limit=limit, headless=headless)
            )

            if not self.running:
                self.log("[!] Stopped by user")
                self._finish()
                return

            self.log(f"[+] Found {len(leads)} businesses")
            self.leads = leads
            self.update_stats()

            if not leads:
                self.log("[!] No businesses found")
                self._finish()
                return

            self.set_progress(f"Analyzing {len(leads)} websites...")
            self.log(f"[*] Analyzing websites...")
            leads = loop.run_until_complete(analyze_leads(leads))

            self.leads = leads
            self.update_stats()

            self.set_progress("Saving results...")
            timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M")
            safe_query = query.replace(" ", "_")[:30]
            base_name = f"leads_{safe_query}_{timestamp}"

            save_csv(leads, OUTPUT_DIR / f"{base_name}.csv")
            save_excel(leads, OUTPUT_DIR / f"{base_name}.xlsx")

            try:
                new_count, total_count = append_to_master(leads, query)
                self.total_master = total_count
                self.update_stats()
                self.log(f"[+] Added {new_count} new to master table (total: {total_count})")
            except PermissionError:
                self.log(f"[!] ОШИБКА: all_leads.xlsx открыт в Excel!")
                self.log(f"[!] Закрой Excel и запусти поиск снова")
            except Exception as e:
                self.log(f"[!] Master table error: {e}")

            hot = sum(1 for l in leads if l.get("category") == "HOT")
            self.log(f"\n[+] Done! {len(leads)} businesses, {hot} HOT leads")
            self.set_progress(f"Done! {len(leads)} results saved")

        except Exception as e:
            self.log(f"[ERROR] {e}")
            self.set_progress("Error!")
        finally:
            loop.close()
            self._finish()

    def _finish(self):
        def _do():
            self.progress_bar.stop()
            self.start_btn.config(state="normal")
            self.stop_btn.config(state="disabled")
            if not self.progress_var.get().startswith(("Done", "Error")):
                self.set_progress("Stopped")
        self.root.after(0, _do)

    def open_folder(self):
        path = str(OUTPUT_DIR)
        if os.name == "nt":
            os.startfile(path)
        else:
            subprocess.Popen(["xdg-open", path])

    # ─────── MESSAGING ───────

    def _get_selected_categories(self):
        cats = []
        if self.send_hot_var.get():
            cats.append("HOT")
        if self.send_warm_var.get():
            cats.append("WARM")
        if self.send_cold_var.get():
            cats.append("COLD")
        return cats

    def start_checking(self):
        """Step 1: Check which phone numbers have WhatsApp"""
        cats_to_send = self._get_selected_categories()
        if not cats_to_send:
            messagebox.showwarning("Внимание", "Выберите хотя бы одну категорию")
            return

        all_leads = self._load_master_leads()
        if not all_leads:
            messagebox.showwarning("Внимание", "Нет лидов в базе. Сначала запустите поиск.")
            return

        # Filter by category + phone + not already sent/checked-no-wa
        country = self.country_var.get()
        checkable = []
        skipped_no_wa = 0
        skipped_sent = 0
        for lead in all_leads:
            cat = lead.get("category", "")
            if cat not in cats_to_send:
                continue
            phone = normalize_phone(str(lead.get("phone", "") or ""), country)
            if not phone:
                continue
            # Store normalized phone back so messenger gets the right number
            lead = dict(lead)
            lead["phone"] = phone
            if phone in self.sent_phones:
                skipped_sent += 1
                continue
            # Skip phones previously checked as no-WhatsApp
            if phone in self.checked_phones and not self.checked_phones[phone]:
                skipped_no_wa += 1
                continue
            checkable.append(lead)

        daily_limit = self.daily_limit_var.get()
        if len(checkable) > daily_limit:
            checkable = checkable[:daily_limit]

        if not checkable:
            msg = "Нет новых лидов с телефонами для проверки."
            if skipped_no_wa:
                msg += f"\nПропущено (нет WhatsApp): {skipped_no_wa}"
            if skipped_sent:
                msg += f"\nУже отправлено: {skipped_sent}"
            messagebox.showinfo("Инфо", msg)
            return

        extra = ""
        if skipped_no_wa:
            extra += f"\nПропущено (нет WhatsApp): {skipped_no_wa}"
        if skipped_sent:
            extra += f"\nУже отправлено: {skipped_sent}"

        confirm = messagebox.askyesno(
            "Проверка номеров",
            f"Проверить {len(checkable)} номеров на наличие WhatsApp?\n"
            f"Категории: {', '.join(cats_to_send)}\n"
            f"Это займёт ~{len(checkable) * 5} сек"
            f"{extra}"
        )
        if not confirm:
            return

        # Reset UI
        self.verified_leads = []
        self.sending = True
        self.check_btn.config(state="disabled")
        self.send_btn.config(state="disabled")
        self.send_stop_btn.config(state="normal")
        self.send_log_text.delete("1.0", "end")
        self.leads_tree.delete(*self.leads_tree.get_children())
        for key in self.send_stats:
            self.root.after(0, lambda k=key: self.send_stats[k].config(text="0", fg="#F5F5FA"))

        self.thread = threading.Thread(
            target=self._run_checking, args=(checkable,), daemon=True
        )
        self.thread.start()

    def _run_checking(self, leads):
        """Run WhatsApp number check in background thread"""
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

        def on_log(msg):
            self.send_log(msg)

        def on_progress(done, total):
            self.root.after(0, lambda: self.send_stats["checked"].config(
                text=f"{done}/{total}"))

        def should_stop():
            return not self.sending

        try:
            results = loop.run_until_complete(
                check_whatsapp_numbers(
                    leads,
                    on_log=on_log,
                    on_progress=on_progress,
                    should_stop=should_stop,
                )
            )

            # Populate treeview and verified_leads
            wa_count = 0
            for r in results:
                has_wa = r.get("has_whatsapp", False)
                status = "WhatsApp" if has_wa else "Нет"
                tag = "wa" if has_wa else "no_wa"

                self.root.after(0, lambda r=r, s=status, t=tag: self.leads_tree.insert(
                    "", "end",
                    values=(r.get("name", ""), r.get("phone", ""), r.get("category", ""), s),
                    tags=(t,)
                ))

                if has_wa:
                    wa_count += 1
                    self.verified_leads.append(r)

            # Style tags
            self.root.after(0, lambda: self.leads_tree.tag_configure("wa", foreground="#28a745"))
            self.root.after(0, lambda: self.leads_tree.tag_configure("no_wa", foreground="#dc3545"))

            # Update stats
            self.root.after(0, lambda: self.send_stats["checked"].config(
                text=str(len(results))))
            self.root.after(0, lambda: self.send_stats["whatsapp"].config(
                text=str(wa_count), fg="#28a745" if wa_count else "#F5F5FA"))

            # Save checked phones to disk
            for r in results:
                phone = r.get("phone", "")
                if phone:
                    self.checked_phones[phone] = r.get("has_whatsapp", False)
            _save_checked(self.checked_phones)

            if wa_count > 0:
                self.root.after(0, lambda: self.send_btn.config(state="normal"))
                self.send_log(f"\n[+] Готово к отправке: {wa_count} номеров с WhatsApp")
            else:
                self.send_log(f"\n[!] Ни один номер не имеет WhatsApp")

        except Exception as e:
            self.send_log(f"[ERROR] {e}")
        finally:
            loop.close()
            self.sending = False
            self.root.after(0, lambda: self.check_btn.config(state="normal"))
            self.root.after(0, lambda: self.send_stop_btn.config(state="disabled"))

    def start_sending(self):
        """Step 2: Send messages only to verified WhatsApp numbers"""
        if not self.verified_leads:
            messagebox.showwarning("Внимание", "Сначала проверьте номера (Шаг 1)")
            return

        # Get templates
        templates = {}
        cats_to_send = self._get_selected_categories()
        for cat in cats_to_send:
            text = self.template_texts[cat].get("1.0", "end").strip()
            if not text:
                messagebox.showwarning("Внимание", f"Шаблон для {cat} пустой")
                return
            templates[cat] = text

        # Filter verified leads by selected categories
        sendable = [l for l in self.verified_leads if l.get("category", "") in cats_to_send]
        if not sendable:
            messagebox.showinfo("Инфо", "Нет подходящих лидов для отправки")
            return

        city = self.city_var.get().strip()
        confirm = messagebox.askyesno(
            "Отправка",
            f"Отправить {len(sendable)} сообщений через WhatsApp?\n"
            f"Категории: {', '.join(cats_to_send)}\n"
            f"Задержка: {self.delay_min_var.get()}-{self.delay_max_var.get()} сек"
        )
        if not confirm:
            return

        self.sending = True
        self.send_btn.config(state="disabled")
        self.check_btn.config(state="disabled")
        self.send_stop_btn.config(state="normal")

        self.thread = threading.Thread(
            target=self._run_sending,
            args=(sendable, templates, city),
            daemon=True
        )
        self.thread.start()

    def stop_sending(self):
        self.sending = False
        self.send_log("[!] Stopping... will finish current message")
        self.send_stop_btn.config(state="disabled")

    def _run_sending(self, leads, templates, city):
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

        sent_count = 0
        error_count = 0

        def on_log(msg):
            self.send_log(msg)

        def on_progress(done, total):
            pass

        def should_stop():
            return not self.sending

        try:
            results = loop.run_until_complete(
                send_whatsapp_messages(
                    leads, templates, city=city,
                    delay_min=self.delay_min_var.get(),
                    delay_max=self.delay_max_var.get(),
                    on_log=on_log,
                    on_progress=on_progress,
                    should_stop=should_stop,
                )
            )

            # Track sent phones
            for r in results:
                if r["status"] == "sent":
                    sent_count += 1
                    phone = normalize_phone(r.get("phone", ""))
                    if phone:
                        self.sent_phones.add(phone)
                elif r["status"] in ("error", "invalid_phone"):
                    error_count += 1

            _save_sent(self.sent_phones)

            self.root.after(0, lambda: self.send_stats["sent"].config(
                text=str(sent_count), fg="#28a745"))
            self.root.after(0, lambda: self.send_stats["errors"].config(
                text=str(error_count), fg="#dc3545" if error_count else "#F5F5FA"))

            # Update treeview statuses
            for item in self.leads_tree.get_children():
                vals = self.leads_tree.item(item, "values")
                phone = vals[1] if len(vals) > 1 else ""
                for r in results:
                    if r.get("phone") == phone:
                        new_status = "Отправлено" if r["status"] == "sent" else "Ошибка"
                        tag = "sent" if r["status"] == "sent" else "error"
                        self.root.after(0, lambda i=item, v=vals, s=new_status, t=tag: (
                            self.leads_tree.item(i, values=(v[0], v[1], v[2], s), tags=(t,)),
                        ))
                        break

            self.root.after(0, lambda: self.leads_tree.tag_configure("sent", foreground="#28a745"))
            self.root.after(0, lambda: self.leads_tree.tag_configure("error", foreground="#dc3545"))

        except Exception as e:
            self.send_log(f"[ERROR] {e}")
        finally:
            loop.close()
            self.sending = False
            self.root.after(0, lambda: self.send_btn.config(state="normal"))
            self.root.after(0, lambda: self.check_btn.config(state="normal"))
            self.root.after(0, lambda: self.send_stop_btn.config(state="disabled"))


if __name__ == "__main__":
    root = tk.Tk()
    app = LeadGeneratorApp(root)
    root.mainloop()
