import sqlite3

import tkinter as tk
from tkinter import messagebox, filedialog, simpledialog, ttk

import csv

from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.platypus import (
    BaseDocTemplate, Frame, PageTemplate,
    Table, TableStyle, Paragraph, Spacer, Image
)

from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from datetime import datetime
import os
import tempfile
import fitz  # PyMuPDF
from PIL import Image as PILImage, ImageTk

# Predefined label options
PREDEFINED_LABELS = [
    "BLOOD REPORT :",
    "URINE REPORT :",
    "STOOL REPORT :",
    "BIOCHEMISTRY :",
    "HEMATOLOGY :",
    "SEROLOGY :",
    "MICROBIOLOGY :",
]


class LabelSelectionDialog(tk.Toplevel):
    def __init__(self, parent, predefined_labels):
        super().__init__(parent)
        self.title("Select or Add Label")
        self.geometry("400x200")
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()

        self.result = None
        self.predefined_labels = list(predefined_labels)

        self.update_idletasks()
        x = parent.winfo_x() + (parent.winfo_width() // 2) - (self.winfo_width() // 2)
        y = parent.winfo_y() + (parent.winfo_height() // 2) - (self.winfo_height() // 2)
        self.geometry(f"+{x}+{y}")

        main_frame = tk.Frame(self, bg="white", padx=20, pady=20)
        main_frame.pack(fill="both", expand=True)

        tk.Label(
            main_frame, text="Select Label:",
            font=("Arial", 12, "bold"), bg="white"
        ).pack(anchor="w", pady=(0, 10))

        dropdown_frame = tk.Frame(main_frame, bg="white")
        dropdown_frame.pack(fill="x", pady=(0, 10))

        self.label_var = tk.StringVar()
        self.combo = ttk.Combobox(
            dropdown_frame,
            textvariable=self.label_var,
            values=self.predefined_labels,
            font=("Arial", 11),
            state="readonly",
            width=35
        )
        self.combo.pack(side="left", padx=(0, 5))
        if self.predefined_labels:
            self.combo.current(0)

        add_btn = tk.Button(
            dropdown_frame,
            text="+ Add",
            font=("Arial", 10, "bold"),
            bg="#FF9800", fg="white",
            relief="flat", padx=10, pady=2,
            command=self.add_new_label
        )
        add_btn.pack(side="left")

        btn_frame = tk.Frame(main_frame, bg="white")
        btn_frame.pack(fill="x", pady=(20, 0))

        ok_btn = tk.Button(
            btn_frame,
            text="OK",
            font=("Arial", 11, "bold"),
            bg="#2e7d32", fg="white",
            relief="flat", padx=20, pady=5,
            command=self.on_ok
        )
        ok_btn.pack(side="right", padx=(5, 0))

        cancel_btn = tk.Button(
            btn_frame,
            text="Cancel",
            font=("Arial", 11, "bold"),
            bg="#757575", fg="white",
            relief="flat", padx=20, pady=5,
            command=self.on_cancel
        )
        cancel_btn.pack(side="right")

        self.protocol("WM_DELETE_WINDOW", self.on_cancel)

    def add_new_label(self):
        new_label = simpledialog.askstring(
            "Add New Label",
            "Enter new label name:",
            parent=self
        )
        if new_label and new_label.strip():
            new_label = new_label.strip()
            if new_label not in self.predefined_labels:
                self.predefined_labels.append(new_label)
                self.combo["values"] = self.predefined_labels
                self.combo.set(new_label)
                if new_label not in PREDEFINED_LABELS:
                    PREDEFINED_LABELS.append(new_label)

    def on_ok(self):
        self.result = self.label_var.get()
        self.destroy()

    def on_cancel(self):
        self.result = None
        self.destroy()


DB_NAME = "lab_reports.db"
CSV_PATH = "rf_new.csv"

# ---------- DB SETUP ----------

def init_db():
    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS patients (
        patient_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        age INTEGER,
        gender TEXT,
        doctor_name TEXT
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS reports (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        patient_id INTEGER,
        test_name TEXT,
        result TEXT,
        reference_range TEXT,
        order_index INTEGER,
        FOREIGN KEY(patient_id) REFERENCES patients(patient_id)
    )
    """)

    try:
        cur.execute("ALTER TABLE reports ADD COLUMN order_index INTEGER")
    except sqlite3.OperationalError:
        pass

    conn.commit()
    conn.close()


def insert_patient(name, age, gender, doctor_name):
    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()
    cur.execute("""
    INSERT INTO patients (name, age, gender, doctor_name)
    VALUES (?, ?, ?, ?)
    """, (name, age, gender, doctor_name))
    conn.commit()
    pid = cur.lastrowid
    conn.close()
    return pid


def get_selected_tests(patient_id):
    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()
    cur.execute("""
    SELECT id, test_name, result
    FROM reports
    WHERE patient_id = ?
    ORDER BY order_index, id
    """, (patient_id,))
    rows = cur.fetchall()
    conn.close()
    return rows


def get_patient_info(patient_id):
    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()
    cur.execute(
        "SELECT name, age, gender, doctor_name FROM patients WHERE patient_id = ?",
        (patient_id,),
    )
    row = cur.fetchone()
    conn.close()
    return row


def update_test_results(result_dict):
    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()
    for rid, value in result_dict.items():
        cur.execute("UPDATE reports SET result = ? WHERE id = ?", (value, rid))
    conn.commit()
    conn.close()


# ---------- CSV LOADER ----------

def load_test_names(csv_path=CSV_PATH):
    names = []
    with open(csv_path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            name = row.get("test_name", "").strip()
            if name:
                names.append(name)
    return names


def load_reference_data(csv_path=CSV_PATH):
    data = {}
    with open(csv_path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            name = row.get("test_name", "").strip()
            if name:
                data[name] = row
    return data


TEST_NAMES = load_test_names()
TEST_DATA = load_reference_data()

# One entry per CSV row, preserving row and group_name
ALL_TEST_ROWS = []
with open(CSV_PATH, newline="", encoding="utf-8") as f:
    reader = csv.DictReader(f)
    for row in reader:
        tname = (row.get("test_name") or "").strip()
        gname = (row.get("group_name") or "").strip()
        if not tname:
            continue
        key = f"{tname}||{gname}"
        ALL_TEST_ROWS.append({
            "key": key,
            "test_name": tname,
            "group_name": gname,
        })

GROUP_TO_TESTS = {}
for tname, row in TEST_DATA.items():
    group = (row.get("group_name") or "").strip()
    if group:
        GROUP_TO_TESTS.setdefault(group, []).append(tname)


def get_test_group_key(test_name: str):
    """
    Identity key for tests, combining name and group_name from CSV.
    If group_name missing, uses empty string.
    """
    row = TEST_DATA.get(test_name, {})
    group = (row.get("group_name") or "").strip()
    return (test_name, group)


# ---------- NORMAL VALUE LOGIC ----------

def choose_group_for_patient(age, gender):
    try:
        age_val = int(age)
    except (TypeError, ValueError):
        age_val = 0
    gender = (gender or "").strip().lower()
    if age_val < 12:
        return "Kids"
    if gender == "female":
        return "Adult female"
    return "Adult male"


def get_normal_value_text(test_name, age, gender):
    row = TEST_DATA.get(test_name)
    if not row:
        return "-"
    group = choose_group_for_patient(age, gender)
    unit = (row.get("unit") or "").strip()
    ref_text = (row.get("ref_text") or "").strip()

    if group == "Adult male":
        low = (row.get("ref_low_m") or "").strip()
        high = (row.get("ref_high_m") or "").strip()
        suffix = " (Adult male)"
    elif group == "Adult female":
        low = (row.get("ref_low_f") or "").strip()
        high = (row.get("ref_high_f") or "").strip()
        suffix = " (Adult female)"
    else:
        low = (row.get("ref_low_k") or "").strip()
        high = (row.get("ref_high_k") or "").strip()
        suffix = " (Kids)"

    if ref_text and not (low or high):
        return ref_text

    if low and high:
        base = f"{low} – {high}"
        if unit:
            base += f" {unit}"
        return base 

    if low:
        base = low
        if unit:
            base += f" {unit}"
        return base 

    if high:
        base = high
        if unit:
            base += f" {unit}"
        return base 

    return ref_text or "-"


# ---------- HEADER / FOOTER ----------

def draw_header_footer(canvas_obj, doc):
    canvas_obj.saveState()
    page_width, page_height = A4
    right_margin = 0.5 * inch

    try:
        logo_path = "logor.png"
        logo_width = 1.7 * inch
        logo_height = 1.7 * inch
        canvas_obj.drawImage(
            logo_path,
            0.1 * inch,
            page_height - (-0.27) * inch - logo_height,
            width=logo_width,
            height=logo_height,
            preserveAspectRatio=True,
            mask="auto",
        )
    except Exception:
        pass

    canvas_obj.setFont("Helvetica-Bold", 20)
    canvas_obj.setFillColor(colors.HexColor("#FF0000"))
    canvas_obj.drawCentredString(page_width / 2.0, page_height - 50, "SRD COMPUTER DIAGNOSTICS")

    canvas_obj.setFont("Helvetica", 11)
    canvas_obj.setFillColor(colors.HexColor("#050392"))
    canvas_obj.drawCentredString(page_width / 2.0, page_height - 65, "25/2, VALIYA STREET, PORAYAR - 609307")

    canvas_obj.setFont("Helvetica", 12)
    canvas_obj.drawRightString(
        page_width - right_margin,
        page_height - 20,
        "Contact : 9965989212, 8012233959"
    )

    canvas_obj.setLineWidth(0.5)
    canvas_obj.setStrokeColor(colors.HexColor("#050392"))
    canvas_obj.line(-4.5 * inch, page_height - 80, 9.5 * inch, page_height - 80)

    name = getattr(doc, "patient_name", "")
    age = getattr(doc, "patient_age", "")
    gender = getattr(doc, "patient_gender", "")
    doctor_name = getattr(doc, "patient_doctor", "")
    report_date = getattr(doc, "report_date", datetime.now().strftime("%d.%m.%Y"))

    canvas_obj.setFont("Helvetica-Bold", 12)
    canvas_obj.setFillColor(colors.black)
    y = page_height - 95

    canvas_obj.drawString(0.7 * inch, y, f"Patient's Name : {name.upper() if name else ''}")
    y -= 14
    canvas_obj.drawString(0.7 * inch, y, f"Age : {age} Y / {gender}")
    y -= 14
    canvas_obj.drawString(0.7 * inch, y, f"Ref. by Dr. : {doctor_name.upper() if doctor_name else 'SELF'}")
    y -= 14
    canvas_obj.drawString(0.7 * inch, y, f"Date : {report_date}")
    y -= 28

    canvas_obj.setFont("Helvetica-Bold", 13)
    canvas_obj.drawString(0.5 * inch, y, "REPORT :-")

    canvas_obj.setFont("Helvetica", 9)
    canvas_obj.setFillColor(colors.HexColor("#000000"))
    canvas_obj.drawCentredString(7.135 * inch, 0.8 * inch, "TECHNITIAN")

    canvas_obj.setFont("Helvetica", 10)
    canvas_obj.setFillColor(colors.HexColor("#050392"))
    canvas_obj.setLineWidth(0.5)
    canvas_obj.line(-10.5 * inch, 0.6 * inch, 9.5 * inch, 0.6 * inch)
    canvas_obj.drawCentredString(4.153 * inch, 0.4 * inch, "EXTERNAL QUALITY CONTROL CMC VELLORE")

    canvas_obj.restoreState()


# ---------- PDF GENERATION ----------

def generate_pdf_report(patient_id, output_path, report_date=None):
    patient_info = get_patient_info(patient_id)
    if not patient_info:
        raise ValueError("Patient not found")

    name, age, gender, doctor_name = patient_info
    tests = get_selected_tests(patient_id)

    if report_date is None:
        report_date = datetime.now().strftime("%d.%m.%Y")

    doc = BaseDocTemplate(
        output_path,
        pagesize=A4,
        leftMargin=0.7 * inch,
        rightMargin=0.7 * inch,
        topMargin=1.0 * inch,
        bottomMargin=1.0 * inch,
    )

    doc.patient_name = name
    doc.patient_age = age
    doc.patient_gender = gender
    doc.patient_doctor = doctor_name
    doc.report_date = report_date

    page_width, page_height = A4
    frame = Frame(
        doc.leftMargin,
        1.0 * inch,
        page_width - doc.leftMargin - doc.rightMargin,
        page_height - 1.0 * inch - 2.45 * inch,
        id="normal_frame",
        showBoundary=0,
    )

    template = PageTemplate(
        id="with_header_footer",
        frames=[frame],
        onPage=draw_header_footer
    )
    doc.addPageTemplates([template])

    styles = getSampleStyleSheet()
    story = []

    table_data = [["Assay", "Patient's Value", "Normal Value"]]
    label_rows = []

    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()

    for report_id, test_name, result in tests:
        is_label = False
        display_name = test_name

        if test_name.startswith("[LABEL] "):
            is_label = True
            display_name = test_name[len("[LABEL] "):]

        if is_label:
            table_data.append([display_name, "", ""])
            label_rows.append(len(table_data) - 1)
        else:
            ref_info = TEST_DATA.get(test_name, {})
            unit = (ref_info.get("unit") or "").strip()
            patient_value = f"{result} {unit}".strip() if result else "-"

            cur.execute("SELECT reference_range FROM reports WHERE id = ?", (report_id,))
            row = cur.fetchone()
            custom_ref = row[0] if row and row[0] else ""

            if custom_ref:
                normal_value = custom_ref
            else:
                normal_value = get_normal_value_text(test_name, age, gender)

            table_data.append([display_name, patient_value, normal_value])

    conn.close()

    table = Table(
        table_data,
        colWidths=[2.8 * inch, 2.3 * inch, 2.3 * inch],
        repeatRows=1,
    )

    style_commands = [
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#f0f0f0')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.black),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 12),
        ('TOPPADDING', (0, 0), (-1, 0), 4),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 4),
        ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 1), (-1, -1), 10),
        ('TOPPADDING', (0, 1), (-1, -1), 5),
        ('BOTTOMPADDING', (0, 1), (-1, -1), 5),
        ('BACKGROUND', (0, 1), (-1, -1), colors.white),
        ('GRID', (0, 0), (-1, -1), 1, colors.white),
    ]

    for r in label_rows:
        style_commands.append(('FONTNAME', (0, r), (-1, r), 'Helvetica-Bold'))

    table.setStyle(TableStyle(style_commands))
    story.append(table)

    center_style = ParagraphStyle('CenterLine', parent=styles['Normal'], alignment=1)
    story.append(Spacer(1, 0.3 * inch))
    story.append(Paragraph("****END OF REPORT****", center_style))
    story.append(Spacer(1, 0.1 * inch))

    doc.build(story)


# ---------- TKINTER APP ----------

class PatientApp(tk.Tk):
    def __init__(self):
        super().__init__()

        self.title("Lab Report System")
        self.state('zoomed')
        self.configure(bg="#f4f6fb")

        self.current_patient_id = None
        self.current_report_date = datetime.now().strftime("%d.%m.%Y")
        self.preview_temp_pdf = None

        outer_container = tk.Frame(self, bg="#f4f6fb")
        outer_container.pack(fill="both", expand=True)

        self.main_canvas = tk.Canvas(outer_container, bg="#f4f6fb", highlightthickness=0)
        outer_scroll = tk.Scrollbar(outer_container, orient="vertical", command=self.main_canvas.yview)
        self.main_canvas.configure(yscrollcommand=outer_scroll.set)
        outer_scroll.pack(side="right", fill="y")
        self.main_canvas.pack(side="left", fill="both", expand=True)

        self.main_frame = tk.Frame(self.main_canvas, bg="#f4f6fb")
        self.main_canvas.create_window((0, 0), window=self.main_frame, anchor="nw")

        def _on_outer_config(event):
            self.main_canvas.configure(scrollregion=self.main_canvas.bbox("all"))

        self.main_frame.bind("<Configure>", _on_outer_config)

        def _on_outer_mousewheel(event):
            self.main_canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

        self.main_canvas.bind_all("<MouseWheel>", _on_outer_mousewheel)

        def global_scroll_handler(event):
            if event.keysym == "Page_Up":
                self.main_canvas.yview_scroll(-10, "units")
            elif event.keysym == "Page_Down":
                self.main_canvas.yview_scroll(10, "units")
            return "break"

        self.bind("<Next>", global_scroll_handler)
        self.bind("<Prior>", global_scroll_handler)

        self.page1 = tk.Frame(self.main_frame, bg="#f4f6fb")
        self.page2 = tk.Frame(self.main_frame, bg="#f4f6fb")
        self.page3 = tk.Frame(self.main_frame, bg="#f4f6fb")
        self.page4 = tk.Frame(self.main_frame, bg="#f4f6fb")

        for f in (self.page1, self.page2, self.page3, self.page4):
            f.grid(row=0, column=0, sticky="nsew")

        self.preview_image = None
        self.preview_zoom = 1.0
        self.preview_pdf_path = None
        self.preview_pages = []
        self.current_page_index = 0

        self.result_rows = []
        self.selected_result_row = None
        self.drag_source_index = None

        self.build_page1()
        self.build_page2()
        self.build_page3()
        self.build_page4()

        self.show_page(self.page1)

        self.protocol("WM_DELETE_WINDOW", self.on_app_close)

    def on_app_close(self):
        try:
            if getattr(self, "preview_temp_pdf", None):
                if os.path.exists(self.preview_temp_pdf):
                    os.remove(self.preview_temp_pdf)
        except Exception:
            pass
        self.destroy()

    def show_page(self, page):
        page.tkraise()
        if page is self.page1 and hasattr(self, "entry_name"):
            self.entry_name.focus_set()
        if page is self.page2:
            self.bind_all("<Key>", self.page2_key_dispatch)
        else:
            self.unbind_all("<Key>")

    def page2_key_dispatch(self, event):
        if not self.page2.winfo_ismapped():
            return
        if event.keysym in ("Up", "Down", "Left", "Right", "space", "Space", "Return", "Escape"):
            result = self.handle_page2_keys(event)
            if result == "break":
                return "break"

    # ---------- PAGE 1 ----------

    def build_page1(self):
        f = self.page1
        for w in f.winfo_children():
            w.destroy()

        card = tk.Frame(f, bg="white", bd=1, relief="solid")
        card.grid(row=0, column=0, padx=60, pady=60, sticky="n")

        tk.Label(
            card, text="Patient Details",
            font=("Arial", 22, "bold"),
            bg="white"
        ).grid(row=0, column=0, columnspan=3, pady=(10, 20))

        tk.Label(card, text="Patient Name", font=("Arial", 11, "bold"),
                 bg="white").grid(row=1, column=0, pady=5, padx=10, sticky="w")
        self.entry_name = tk.Entry(card, width=30, font=("Arial", 11),
                                   bd=1, relief="solid")
        self.entry_name.grid(row=1, column=1, pady=5, columnspan=2, sticky="w")

        tk.Label(card, text="Age", font=("Arial", 11, "bold"),
                 bg="white").grid(row=2, column=0, pady=5, padx=10, sticky="w")
        age_frame = tk.Frame(card, bg="white")
        age_frame.grid(row=2, column=1, pady=5, columnspan=2, sticky="w")

        tk.Label(age_frame, text="Unit:", font=("Arial", 11, "bold"),
                 bg="white").pack(side="left", padx=4)
        self.age_unit_var = tk.StringVar(value="Year")
        self.combo_age_unit = tk.OptionMenu(
            age_frame, self.age_unit_var, "Year", "Month", "Day",
            command=self.on_age_unit_change
        )
        self.combo_age_unit.config(font=("Arial", 10), bd=0, highlightthickness=0)
        self.combo_age_unit.pack(side="left", padx=4)

        tk.Label(age_frame, text="Value:", font=("Arial", 11, "bold"),
                 bg="white").pack(side="left", padx=4)
        self.entry_age_value = tk.Entry(age_frame, width=6,
                                        font=("Arial", 11),
                                        bd=1, relief="solid")
        self.entry_age_value.pack(side="left", padx=4)
        self.entry_age_value.insert(0, "0")

        tk.Label(card, text="Gender", font=("Arial", 11, "bold"),
                 bg="white").grid(row=3, column=0, pady=5, padx=10, sticky="w")
        self.gender_var = tk.StringVar(value="Male")
        gender_frame = tk.Frame(card, bg="white")
        gender_frame.grid(row=3, column=1, pady=5, columnspan=2, sticky="w")
        for text in ("Male", "Female", "Others"):
            tk.Radiobutton(
                gender_frame, text=text, value=text, variable=self.gender_var,
                font=("Arial", 11), bg="white", selectcolor="#e3f2fd",
                activebackground="white"
            ).pack(side="left", padx=6)

        tk.Label(card, text="Doctor Name", font=("Arial", 11, "bold"),
                 bg="white").grid(row=4, column=0, pady=5, padx=10, sticky="w")
        self.entry_doctor = tk.Entry(card, width=30, font=("Arial", 11),
                                     bd=1, relief="solid")
        self.entry_doctor.grid(row=4, column=1, pady=5, columnspan=2, sticky="w")

        tk.Label(card, text="Date", font=("Arial", 11, "bold"),
                 bg="white").grid(row=5, column=0, pady=5, padx=10, sticky="w")
        self.entry_date = tk.Entry(card, width=15, font=("Arial", 11),
                                   bd=1, relief="solid")
        self.entry_date.grid(row=5, column=1, pady=5, sticky="w")
        self.entry_date.insert(0, datetime.now().strftime("%d.%m.%Y"))

        btn_next = tk.Button(
            card, text="Next →",
            font=("Arial", 11, "bold"),
            bg="#2e7d32", fg="white",
            activebackground="#1b5e20",
            activeforeground="white",
            relief="flat", padx=16, pady=6,
            command=self.on_next_page1
        )
        btn_next.grid(row=6, column=2, pady=20, padx=10, sticky="e")

        self.entry_name.focus_set()

        def go_from_name(event):
            if not self.entry_name.get().strip():
                messagebox.showerror("Error", "Name is required.")
                self.entry_name.focus_set()
                return "break"
            self.entry_age_value.focus_set()
            return "break"

        def go_from_age(event):
            age_value = self.entry_age_value.get().strip()
            if age_value:
                try:
                    int(age_value)
                except ValueError:
                    messagebox.showerror("Error", "Age value must be a number.")
                    self.entry_age_value.focus_set()
                    return "break"
            self.entry_doctor.focus_set()
            return "break"

        def submit_or_stay(event):
            name = self.entry_name.get().strip()
            if not name:
                messagebox.showerror("Error", "Name is required.")
                self.entry_name.focus_set()
                return "break"
            age_value = self.entry_age_value.get().strip()
            if age_value:
                try:
                    int(age_value)
                except ValueError:
                    messagebox.showerror("Error", "Age value must be a number.")
                    self.entry_age_value.focus_set()
                    return "break"
            self.on_next_page1()
            return "break"

        self.entry_name.bind("<Return>", go_from_name)
        self.entry_age_value.bind("<Return>", go_from_age)
        self.entry_doctor.bind("<Return>", submit_or_stay)
        self.entry_date.bind("<Return>", submit_or_stay)

    def on_age_unit_change(self, value):
        pass

    def on_next_page1(self):
        name = self.entry_name.get().strip()
        age_value = self.entry_age_value.get().strip()
        age_unit = self.age_unit_var.get()
        gender = self.gender_var.get().strip()
        doctor = self.entry_doctor.get().strip()
        report_date = self.entry_date.get().strip() or datetime.now().strftime("%d.%m.%Y")
        self.current_report_date = report_date

        if not name:
            messagebox.showerror("Error", "Name is required.")
            return
        try:
            age_val = int(age_value) if age_value else 0
        except ValueError:
            messagebox.showerror("Error", "Age value must be a number.")
            return

        age_display = f"{age_val} {age_unit}" if age_val > 0 else "Unknown"

        if self.current_patient_id is None:
            conn = sqlite3.connect(DB_NAME)
            cur = conn.cursor()
            cur.execute("""
            INSERT INTO patients (name, age, gender, doctor_name)
            VALUES (?, ?, ?, ?)
            """, (name, age_val, gender, doctor))
            conn.commit()
            self.current_patient_id = cur.lastrowid
            conn.close()
        else:
            conn = sqlite3.connect(DB_NAME)
            cur = conn.cursor()
            cur.execute("""
            UPDATE patients
            SET name = ?, age = ?, gender = ?, doctor_name = ?
            WHERE patient_id = ?
            """, (name, age_val, gender, doctor, self.current_patient_id))
            conn.commit()
            conn.close()

        info_text = (
            f"Patient ID: {self.current_patient_id}\n"
            f"Name: {name}\n"
            f"Age: {age_display}\n"
            f"Gender: {gender}\n"
            f"Doctor: {doctor}\n"
            f"Date: {report_date}"
        )
        self.lbl_info_p2.config(text=info_text)
        self.lbl_info_p3.config(text=info_text)
        self.lbl_info_p4.config(text=info_text)

        self.show_page(self.page2)

    # ---------- PAGE 2 ----------

    def build_page2(self):
        f = self.page2
        for w in f.winfo_children():
            w.destroy()

        f.grid_columnconfigure(0, weight=3)
        f.grid_columnconfigure(1, weight=1)

        header_frame = tk.Frame(f)
        header_frame.grid(row=0, column=0, columnspan=2, sticky="nsew", padx=20, pady=(15, 5))
        header_frame.grid_columnconfigure(0, weight=1)

        self.lbl_info_p2 = tk.Label(header_frame, text="Patient ID: -", font=("Arial", 12), justify="left")
        self.lbl_info_p2.grid(row=0, column=0, sticky="w", padx=5)

        tk.Label(header_frame, text="Select Tests", font=("Arial", 18, "bold")).grid(
            row=0, column=1, sticky="e", padx=10
        )

        tests_card = tk.Frame(f, bg="white", bd=1, relief="solid")
        tests_card.grid(row=1, column=0, sticky="nsew", padx=(20, 5), pady=(5, 20))

        self.checkbox_frame = tk.Frame(tests_card, bg="white")
        self.checkbox_frame.grid(row=0, column=0, sticky="nw", padx=10, pady=10)

        self.test_vars = {}          # key -> IntVar
        self.checkbox_widgets = []
        self.checkbox_grid = []
        self.test_choose_order = []  # list of keys in click order
        self.key_to_testname = {}    # key -> test_name

        cols = 4
        row = 0
        col = 0
        current_row_widgets = []

        for row_info in ALL_TEST_ROWS:
            key = row_info["key"]
            tname = row_info["test_name"]
            gname = row_info["group_name"]

            if gname:
                display = f"{tname} "
            else:
                display = tname

            var = tk.IntVar(value=0)
            self.key_to_testname[key] = tname

            def make_toggle(k=key, v=var):
                def _on_toggle():
                    if v.get() == 1:
                        if k not in self.test_choose_order:
                            self.test_choose_order.append(k)
                    else:
                        if k in self.test_choose_order:
                            self.test_choose_order.remove(k)
                return _on_toggle

            cb = tk.Checkbutton(
                self.checkbox_frame,
                text=display,
                variable=var,
                command=make_toggle(),
                anchor="w",
                justify="left",
                font=("Arial", 11),
                bg="white",
                activebackground="white",
                selectcolor="#e3f2fd"
            )
            cb.grid(row=row, column=col, sticky="w", padx=6, pady=3)

            self.test_vars[key] = var
            self.checkbox_widgets.append(cb)
            current_row_widgets.append(cb)

            col += 1
            if col == cols:
                self.checkbox_grid.append(current_row_widgets)
                current_row_widgets = []
                col = 0
                row += 1

        if current_row_widgets:
            self.checkbox_grid.append(current_row_widgets)

        if self.checkbox_widgets:
            self.checkbox_widgets[0].focus_set()

        btn_panel = tk.Frame(f)
        btn_panel.grid(row=1, column=1, sticky="n", padx=(5, 20), pady=(5, 20))

        btn_back = tk.Button(
            btn_panel,
            text="← Back (Esc)",
            font=("Arial", 11, "bold"),
            bg="#546e7a", fg="white",
            relief="flat", padx=12, pady=5,
            width=14,
            command=lambda: self.show_page(self.page1)
        )
        btn_back.pack(pady=6, anchor="n")

        btn_clear = tk.Button(
            btn_panel,
            text="Unselect All",
            font=("Arial", 11, "bold"),
            bg="#b71c1c", fg="white",
            relief="flat", padx=12, pady=5,
            width=14,
            command=self.unselect_all_tests
        )
        btn_clear.pack(pady=6, anchor="n")

        group_frame = tk.LabelFrame(btn_panel, text="Select by Group", padx=4, pady=4)
        group_frame.pack(pady=5, anchor="n", fill="x")

        self.group_var = tk.StringVar(value="")
        group_names = sorted(GROUP_TO_TESTS.keys())

        if group_names:
            self.group_var.set(group_names[0])

        group_combo = ttk.Combobox(
            group_frame,
            textvariable=self.group_var,
            values=group_names,
            state="readonly",
            width=18
        )
        group_combo.pack(pady=2)

        btn_group_select = tk.Button(
            group_frame,
            text="Select Group Tests",
            command=self.select_tests_by_group,
            width=16
        )
        btn_group_select.pack(pady=2)

        btn_next = tk.Button(
            btn_panel,
            text="Save & Next → (Enter)",
            font=("Arial", 11, "bold"),
            bg="#2e7d32", fg="white",
            relief="flat", padx=12, pady=6,
            width=18,
            command=self.on_next_page2
        )
        btn_next.pack(pady=6, anchor="n")

    def unselect_all_tests(self):
        for key, var in self.test_vars.items():
            var.set(0)
        self.test_choose_order.clear()

    def page2_focus_position(self):
        if not getattr(self, "checkbox_grid", None):
            return None, None
        widget = self.focus_get()
        for r, row_widgets in enumerate(self.checkbox_grid):
            for c, cb in enumerate(row_widgets):
                if cb is widget:
                    return r, c
        return None, None

    def page2_focus_rc(self, r, c):
        if not self.checkbox_grid:
            return
        r = max(0, min(len(self.checkbox_grid) - 1, r))
        c = max(0, min(len(self.checkbox_grid[r]) - 1, c))
        self.checkbox_grid[r][c].focus_set()

    def handle_page2_keys(self, event):
        ks = event.keysym
        if ks in ("Up", "Down", "Left", "Right"):
            r, c = self.page2_focus_position()
            if r is None or c is None:
                if getattr(self, "checkbox_widgets", []):
                    self.checkbox_widgets[0].focus_set()
                return "break"
            if ks == "Up":
                r -= 1
            elif ks == "Down":
                r += 1
            elif ks == "Left":
                c -= 1
            elif ks == "Right":
                c += 1
            self.page2_focus_rc(r, c)
            return "break"
        elif ks in ("space", "Space"):
            widget = self.focus_get()
            if widget in getattr(self, "checkbox_widgets", []):
                return "break"
            else:
                if getattr(self, "checkbox_widgets", []):
                    self.checkbox_widgets[0].focus_set()
                return "break"
        elif ks == "Return":
            self.on_next_page2()
            return "break"
        elif ks == "Escape":
            self.show_page(self.page1)
            return "break"
        return "break"

    def on_next_page2(self):
        if not self.current_patient_id:
            messagebox.showerror("Error", "No patient selected.")
            return

        selected_keys = [k for k, var in self.test_vars.items() if var.get() == 1]
        if not selected_keys:
            messagebox.showwarning("No selection", "Please select at least one test.")
            return

        ordered_selected = []
        selected_group_keys = set()

        for k in self.test_choose_order:
            if k in selected_keys:
                tname = self.key_to_testname[k]
                key = get_test_group_key(tname)
                if key not in selected_group_keys:
                    ordered_selected.append(tname)
                    selected_group_keys.add(key)

        for k in selected_keys:
            tname = self.key_to_testname[k]
            key = get_test_group_key(tname)
            if key not in selected_group_keys:
                ordered_selected.append(tname)
                selected_group_keys.add(key)

        conn = sqlite3.connect(DB_NAME)
        cur = conn.cursor()

        cur.execute(
            "SELECT id, test_name FROM reports WHERE patient_id = ? ORDER BY order_index, id",
            (self.current_patient_id,)
        )
        rows = cur.fetchall()

        existing_by_key = {}
        for _id, tname in rows:
            key = get_test_group_key(tname)
            if key not in existing_by_key:
                existing_by_key[key] = (_id, tname)

        selected_key_set = {get_test_group_key(name) for name in ordered_selected}

        to_delete_ids = [
            _id for key, (_id, tname) in existing_by_key.items()
            if key not in selected_key_set
        ]
        if to_delete_ids:
            cur.execute(
                f"DELETE FROM reports WHERE id IN ({','.join(['?'] * len(to_delete_ids))})",
                to_delete_ids
            )

        cur.execute(
            "SELECT COALESCE(MAX(order_index), 0) FROM reports WHERE patient_id = ?",
            (self.current_patient_id,)
        )
        start = cur.fetchone()[0] or 0
        order = start

        existing_key_set = set(existing_by_key.keys())
        for name in ordered_selected:
            key = get_test_group_key(name)
            if key not in existing_key_set:
                order += 1
                cur.execute(
                    """
                    INSERT INTO reports (patient_id, test_name, result, reference_range, order_index)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (self.current_patient_id, name, "", "", order)
                )

        conn.commit()
        conn.close()

        self.build_result_entries()
        self.show_page(self.page3)

    # ---------- PAGE 3 ----------

    def build_page3(self):
        f = self.page3
        for w in f.winfo_children():
            w.destroy()

        f.grid_rowconfigure(1, weight=1)
        f.grid_columnconfigure(0, weight=3)
        f.grid_columnconfigure(1, weight=1)

        header_frame = tk.Frame(f)
        header_frame.grid(row=0, column=0, columnspan=2, sticky="nsew", padx=5, pady=5)
        header_frame.grid_columnconfigure(0, weight=1)

        self.lbl_info_p3 = tk.Label(header_frame, text="Patient ID: -", font=("Helvetica", 16), justify="left")
        self.lbl_info_p3.grid(row=0, column=0, sticky="w", padx=5)

        tk.Label(header_frame, text="Enter Test Results (Tab to navigate)", font=("Helvetica", 18, "bold")).grid(
            row=0, column=1, sticky="w", padx=10
        )

        container = tk.Frame(f, bd=1, relief="sunken")
        container.grid(row=1, column=0, sticky="nsew", padx=5, pady=5)
        container.grid_rowconfigure(0, weight=1)
        container.grid_columnconfigure(0, weight=1)

        canvas_widget = tk.Canvas(container, highlightthickness=0)
        scrollbar = tk.Scrollbar(container, orient="vertical", command=canvas_widget.yview)

        self.results_frame = tk.Frame(canvas_widget)
        self.results_frame.bind(
            "<Configure>",
            lambda e: canvas_widget.configure(scrollregion=canvas_widget.bbox("all"))
        )

        canvas_widget.create_window((0, 0), window=self.results_frame, anchor="nw")
        canvas_widget.configure(yscrollcommand=scrollbar.set)
        canvas_widget.grid(row=0, column=0, sticky="nsew")
        scrollbar.grid(row=0, column=1, sticky="ns")

        def _on_mousewheel(event):
            canvas_widget.yview_scroll(int(-1 * (event.delta / 120)), "units")

        canvas_widget.bind("<Enter>", lambda e: canvas_widget.bind_all("<MouseWheel>", _on_mousewheel))
        canvas_widget.bind("<Leave>", lambda e: canvas_widget.unbind_all("<MouseWheel>"))

        self.result_entries = {}
        self.result_rows = []
        self.entry_order = []
        self.selected_result_row = None
        self.drag_source_index = None

        btn_panel = tk.Frame(f)
        btn_panel.grid(row=1, column=1, sticky="nw", padx=5, pady=5)

        btn_back = tk.Button(
            btn_panel,
            text="← Back (Esc)",
            command=lambda: self.show_page(self.page2),
            width=12
        )
        btn_back.pack(pady=5, anchor="n")

        btn_up = tk.Button(
            btn_panel,
            text="Move Up",
            command=self.move_selected_row_up,
            width=12
        )
        btn_up.pack(pady=5, anchor="n")

        btn_down = tk.Button(
            btn_panel,
            text="Move Down",
            command=self.move_selected_row_down,
            width=12
        )
        btn_down.pack(pady=5, anchor="n")

        btn_add_label = tk.Button(
            btn_panel,
            text="Add Label",
            command=self.add_custom_label_row,
            width=12
        )
        btn_add_label.pack(pady=5, anchor="n")

        btn_del_label = tk.Button(
            btn_panel,
            text="Delete Label",
            command=self.delete_selected_label,
            width=12
        )
        btn_del_label.pack(pady=5, anchor="n")

        btn_new_test = tk.Button(
            btn_panel,
            text="New Test",
            command=self.add_custom_test_row,
            width=12
        )
        btn_new_test.pack(pady=5, anchor="n")

        btn_next = tk.Button(
            btn_panel,
            text="Save & Next → (Return)",
            command=self.on_next_page3,
            width=16
        )
        btn_next.pack(pady=5, anchor="n")

        self.build_result_entries()

        f.focus_set()
        f.bind("<Escape>", lambda e: self.show_page(self.page2))

    def build_result_entries(self):
        for w in self.results_frame.winfo_children():
            w.destroy()

        self.result_entries.clear()
        self.result_rows = []
        self.entry_order = []
        self.selected_result_row = None

        if not self.current_patient_id:
            return

        tests = get_selected_tests(self.current_patient_id)

        seen_keys = set()
        unique_tests = []
        for report_id, test_name, result in tests:
            if test_name.startswith("[LABEL] "):
                unique_tests.append((report_id, test_name, result))
                continue
            key = get_test_group_key(test_name)
            if key in seen_keys:
                continue
            seen_keys.add(key)
            unique_tests.append((report_id, test_name, result))

        row = 0
        for report_id, test_name, result in unique_tests:
            is_label = False
            display_name = test_name

            if test_name.startswith("[LABEL] "):
                is_label = True
                display_name = test_name[len("[LABEL] "):]

            if is_label:
                lbl = tk.Label(self.results_frame, text=display_name, anchor="w",
                               font=("Helvetica", 11, "bold"))
            else:
                lbl = tk.Label(self.results_frame, text=display_name, anchor="w")

            lbl.grid(row=row, column=0, padx=5, pady=3, sticky="w")

            e = tk.Entry(self.results_frame, width=25)
            e.grid(row=row, column=1, padx=5, pady=3, sticky="w")

            if (result and not is_label):
                e.insert(0, result)

            self.result_entries[report_id] = e
            self.entry_order.append(e)
            self.result_rows.append({
                "report_id": report_id,
                "label": lbl,
                "entry": e,
                "is_label": is_label,
                "label_text": display_name if is_label else None,
            })

            def _on_row_click(event, widget=lbl):
                for i, r in enumerate(self.result_rows):
                    if r["label"] is widget or r["entry"] is widget:
                        self.select_result_row(i)
                        break

            lbl.bind("<Button-1>", _on_row_click)
            e.bind("<Button-1>", lambda ev, w=e: _on_row_click(ev, w))

            row += 1

        if self.result_rows:
            self.result_rows[0]["entry"].focus_set()

        self._rebuild_entry_order_bindings()

    def _rebuild_entry_order_bindings(self):
        self.entry_order = []
        for row in self.result_rows:
            self.entry_order.append(row["entry"])

        for idx, entry in enumerate(self.entry_order):
            entry.unbind("<Return>")

            def make_handler(i):
                def _on_return(event):
                    if i < len(self.entry_order) - 1:
                        self.entry_order[i + 1].focus_set()
                    else:
                        self.on_next_page3()
                    return "break"
                return _on_return

            entry.bind("<Return>", make_handler(idx))

    def select_result_row(self, idx):
        if not (0 <= idx < len(self.result_rows)):
            return

        for row in self.result_rows:
            row["label"].config(bg=self.results_frame["bg"])
            row["entry"].config(bg="white")

        self.selected_result_row = idx
        self.result_rows[idx]["label"].config(bg="#d0ebff")
        self.result_rows[idx]["entry"].config(bg="#e6f2ff")
        self.result_rows[idx]["entry"].focus_set()

    def _regrid_result_rows(self):
        for i, row in enumerate(self.result_rows):
            row["label"].grid(row=i, column=0, padx=5, pady=3, sticky="w")
            row["entry"].grid(row=i, column=1, padx=5, pady=3, sticky="w")

    def move_selected_row_up(self):
        if self.selected_result_row is None or self.selected_result_row <= 0:
            return
        i = self.selected_result_row
        self.result_rows[i - 1], self.result_rows[i] = self.result_rows[i], self.result_rows[i - 1]
        self._regrid_result_rows()
        self.select_result_row(i - 1)
        self._rebuild_entry_order_bindings()

    def move_selected_row_down(self):
        if self.selected_result_row is None or self.selected_result_row >= len(self.result_rows) - 1:
            return
        i = self.selected_result_row
        self.result_rows[i + 1], self.result_rows[i] = self.result_rows[i], self.result_rows[i + 1]
        self._regrid_result_rows()
        self.select_result_row(i + 1)
        self._rebuild_entry_order_bindings()

    def add_custom_label_row(self):
        if not self.current_patient_id:
            messagebox.showerror("Error", "No patient selected.")
            return

        dialog = LabelSelectionDialog(self, PREDEFINED_LABELS)
        self.wait_window(dialog)

        label_text = dialog.result
        if not label_text:
            return

        special_name = f"[LABEL] {label_text}"

        conn = sqlite3.connect(DB_NAME)
        cur = conn.cursor()
        cur.execute(
            "SELECT COALESCE(MAX(order_index), 0) FROM reports WHERE patient_id = ?",
            (self.current_patient_id,)
        )
        start = cur.fetchone()[0] or 0
        order = start + 1

        cur.execute(
            """
            INSERT INTO reports (patient_id, test_name, result, reference_range, order_index)
            VALUES (?, ?, ?, ?, ?)
            """,
            (self.current_patient_id, special_name, "", "", order)
        )
        conn.commit()
        new_id = cur.lastrowid
        conn.close()

        row_idx = len(self.result_rows)

        lbl = tk.Label(
            self.results_frame,
            text=label_text,
            anchor="w",
            font=("Helvetica", 11, "bold"),
            cursor="hand2"
        )
        lbl.grid(row=row_idx, column=0, padx=5, pady=3, sticky="w")

        e = tk.Entry(self.results_frame, width=25)
        e.grid(row=row_idx, column=1, padx=5, pady=3, sticky="w")
        e.insert(0, "")

        self.result_entries[new_id] = e
        self.entry_order.append(e)
        self.result_rows.append({
            "report_id": new_id,
            "label": lbl,
            "entry": e,
            "is_label": True,
            "label_text": label_text,
        })

        def make_drag_handlers(idx):
            def on_drag_start(event):
                self.drag_source_index = idx
                self.select_result_row(idx)

            def on_drag_motion(event):
                if self.drag_source_index is None:
                    return
                try:
                    widget = event.widget.winfo_containing(event.x_root, event.y_root)
                except Exception:
                    return
                target_idx = None
                for i, r in enumerate(self.result_rows):
                    if r["label"] == widget or r["entry"] == widget:
                        target_idx = i
                        break
                for r in self.result_rows:
                    r["label"].config(relief="flat")
                if target_idx is not None and target_idx != self.drag_source_index:
                    self.result_rows[target_idx]["label"].config(relief="solid", bd=2)

            def on_drag_release(event):
                if self.drag_source_index is None:
                    return
                try:
                    widget = event.widget.winfo_containing(event.x_root, event.y_root)
                except Exception:
                    widget = None
                target_idx = None
                if widget:
                    for i, r in enumerate(self.result_rows):
                        if r["label"] == widget or r["entry"] == widget:
                            target_idx = i
                            break
                if target_idx is not None and target_idx != self.drag_source_index:
                    self.result_rows[self.drag_source_index], self.result_rows[target_idx] = (
                        self.result_rows[target_idx],
                        self.result_rows[self.drag_source_index],
                    )
                    self._regrid_result_rows()
                    self.select_result_row(target_idx)
                    self._rebuild_entry_order_bindings()
                self.drag_source_index = None
                for r in self.result_rows:
                    r["label"].config(relief="flat")

            return on_drag_start, on_drag_motion, on_drag_release

        drag_start, drag_motion, drag_release = make_drag_handlers(row_idx)

        lbl.bind("<Button-1>", drag_start)
        lbl.bind("<B1-Motion>", drag_motion)
        lbl.bind("<ButtonRelease-1>", drag_release)

        def _on_entry_click(event):
            self.select_result_row(row_idx)

        e.bind("<Button-1>", _on_entry_click)

        self.select_result_row(row_idx)
        self._rebuild_entry_order_bindings()

    def delete_selected_label(self):
        if self.selected_result_row is None:
            messagebox.showwarning("No selection", "Please select a row to delete.")
            return

        row_info = self.result_rows[self.selected_result_row]
        report_id = row_info["report_id"]

        conn = sqlite3.connect(DB_NAME)
        cur = conn.cursor()
        cur.execute("DELETE FROM reports WHERE id = ?", (report_id,))
        conn.commit()
        conn.close()

        self.build_result_entries()

    def add_custom_test_row(self):
        if not self.current_patient_id:
            messagebox.showerror("Error", "No patient selected.")
            return

        self.lift()
        self.attributes("-topmost", True)
        self.update_idletasks()

        name = simpledialog.askstring("New Test", "Enter test name:", parent=self)
        if not name:
            self.attributes("-topmost", False)
            return

        result = simpledialog.askstring("New Test", "Enter result (Patient's value):", parent=self)
        if result is None:
            self.attributes("-topmost", False)
            return

        normal_value = simpledialog.askstring("New Test", "Enter normal value (reference):", parent=self)
        if normal_value is None:
            self.attributes("-topmost", False)
            return

        self.attributes("-topmost", False)

        conn = sqlite3.connect(DB_NAME)
        cur = conn.cursor()
        cur.execute("SELECT COALESCE(MAX(order_index), 0) FROM reports WHERE patient_id = ?", (self.current_patient_id,))
        start = cur.fetchone()[0] or 0
        order = start + 1

        cur.execute(
            """
            INSERT INTO reports (patient_id, test_name, result, reference_range, order_index)
            VALUES (?, ?, ?, ?, ?)
            """,
            (self.current_patient_id, name, result, normal_value, order)
        )

        conn.commit()
        conn.close()

        self.build_result_entries()

    def select_tests_by_group(self):
        group = getattr(self, "group_var", None)
        if group is None:
            return
        group_name = group.get().strip()
        if not group_name:
            return

        # Only rows whose CSV group_name matches the selected group
        count = 0
        for row_info in ALL_TEST_ROWS:
            tname = row_info["test_name"]
            gname = row_info["group_name"]
            if gname != group_name:
                continue

            key = row_info["key"]  # unique per (test_name, group_name)
            var = self.test_vars.get(key)
            if var is not None:
                if var.get() == 0:
                    var.set(1)
                    if key not in self.test_choose_order:
                        self.test_choose_order.append(key)
                count += 1

        if count == 0:
            messagebox.showinfo(
                "Info",
                f"No matching checkboxes for group '{group_name}' on the Select Tests page."
            )
        else:
            messagebox.showinfo(
                "Group selected",
                f"Selected {count} tests for group '{group_name}'.\n"
                "Go to Page 2 (Select Tests) to review them."
            )


    def on_next_page3(self):
        if not self.current_patient_id:
            messagebox.showerror("Error", "No patient selected.")
            return

        for e in getattr(self, "entry_order", []):
            e.config(bg="white")

        empty_entries = []
        for report_id, entry in self.result_entries.items():
            row_info = next((r for r in self.result_rows if r["report_id"] == report_id), None)
            if row_info and row_info.get("is_label"):
                continue
            if not entry.get().strip():
                empty_entries.append(entry)

        if empty_entries:
            for e in empty_entries:
                e.config(bg="#ffcccc")
            empty_entries[0].focus_set()
            messagebox.showwarning(
                "Missing values",
                "Please fill all test results. Empty fields are highlighted in red."
            )
            return

        conn = sqlite3.connect(DB_NAME)
        cur = conn.cursor()
        order = 0
        for row_info in self.result_rows:
            order += 1
            rid = row_info["report_id"]
            cur.execute("UPDATE reports SET order_index = ? WHERE id = ?", (order, rid))
        conn.commit()
        conn.close()

        result_dict = {}
        for report_id, entry in self.result_entries.items():
            result_dict[report_id] = entry.get().strip()
        update_test_results(result_dict)

        patient_info = get_patient_info(self.current_patient_id)
        if patient_info:
            name, age, gender, doctor = patient_info
            info_text = (
                f"Patient ID: {self.current_patient_id}\n"
                f"Name: {name}\n"
                f"Age: {age}\n"
                f"Gender: {gender}\n"
                f"Doctor: {doctor}\n"
                f"Date: {self.current_report_date}"
            )
            self.lbl_info_p4.config(text=info_text)

        self.show_page(self.page4)

    # ---------- PAGE 4 + PREVIEW (unchanged) ----------

    def build_page4(self):
        f = self.page4
        for w in f.winfo_children():
            w.destroy()

        f.grid_rowconfigure(1, weight=1)
        f.grid_columnconfigure(0, weight=7)
        f.grid_columnconfigure(1, weight=1)

        header_frame = tk.Frame(f)
        header_frame.grid(row=0, column=0, columnspan=2, sticky="nsew", padx=5, pady=5)
        header_frame.grid_columnconfigure(0, weight=1)

        self.lbl_info_p4 = tk.Label(header_frame, text="Patient ID: -", font=("Helvetica", 16), justify="left")
        self.lbl_info_p4.grid(row=0, column=0, sticky="w", padx=5)

        tk.Label(header_frame, text="Preview & Generate Report", font=("Helvetica", 18, "bold")).grid(
            row=0, column=1, sticky="w", padx=10
        )

        nav_frame = tk.Frame(f)
        nav_frame.grid(row=0, column=1, sticky="ne", padx=5, pady=5)

        self.page_nav_label = tk.Label(nav_frame, text="Page 1 of 1", font=("Helvetica", 11))
        self.page_nav_label.pack(side="left", padx=5)

        self.btn_prev_page = tk.Button(nav_frame, text="◀ Prev", command=self.prev_preview_page, width=6, state="disabled")
        self.btn_prev_page.pack(side="left", padx=2)

        self.btn_next_page = tk.Button(nav_frame, text="Next ▶", command=self.next_preview_page, width=6, state="disabled")
        self.btn_next_page.pack(side="left", padx=2)

        preview_container = tk.Frame(f, bd=1, relief="sunken")
        preview_container.grid(row=1, column=0, sticky="nsew", padx=5, pady=5)
        preview_container.grid_rowconfigure(0, weight=1)
        preview_container.grid_columnconfigure(0, weight=1)

        self.preview_canvas = tk.Canvas(
            preview_container,
            bg="grey",
            width=400,
            height=100
        )
        self.preview_canvas.grid(row=0, column=0, sticky="nsew")

        scroll_y = tk.Scrollbar(preview_container, orient="vertical", command=self.preview_canvas.yview)
        scroll_y.grid(row=0, column=1, sticky="ns")

        scroll_x = tk.Scrollbar(preview_container, orient="horizontal", command=self.preview_canvas.xview)
        scroll_x.grid(row=1, column=0, sticky="ew")

        self.preview_canvas.configure(
            yscrollcommand=scroll_y.set,
            xscrollcommand=scroll_x.set
        )

        def _on_canvas_mousewheel(event):
            self.preview_canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

        def _on_canvas_key(event):
            if event.keysym == "Up":
                self.preview_canvas.yview_scroll(-3, "units")
            elif event.keysym == "Down":
                self.preview_canvas.yview_scroll(3, "units")
            elif event.keysym == "Left":
                self.preview_canvas.xview_scroll(-3, "units")
            elif event.keysym == "Right":
                self.preview_canvas.xview_scroll(3, "units")
            elif event.keysym == "Home":
                self.preview_canvas.yview_moveto(0)
            elif event.keysym == "End":
                self.preview_canvas.yview_moveto(1)
            elif event.keysym == "Page_Up":
                self.prev_preview_page()
            elif event.keysym == "Page_Down":
                self.next_preview_page()

        self.preview_canvas.bind("<Enter>", lambda e: self.preview_canvas.bind_all("<MouseWheel>", _on_canvas_mousewheel))
        self.preview_canvas.bind("<Leave>", lambda e: self.preview_canvas.unbind_all("<MouseWheel>"))
        self.preview_canvas.bind("<Key>", _on_canvas_key)

        btn_panel = tk.Frame(f)
        btn_panel.grid(row=1, column=1, sticky="nw", padx=5, pady=5)

        btn_back = tk.Button(
            btn_panel,
            text="← Back (Esc)",
            command=lambda: self.show_page(self.page3),
            width=14
        )
        btn_back.pack(pady=5, anchor="n")

        btn_zoom_minus = tk.Button(
            btn_panel,
            text="Zoom -",
            command=self.zoom_out,
            width=14
        )
        btn_zoom_minus.pack(pady=5, anchor="n")

        btn_zoom_plus = tk.Button(
            btn_panel,
            text="Zoom +",
            command=self.zoom_in,
            width=14
        )
        btn_zoom_plus.pack(pady=5, anchor="n")

        btn_generate = tk.Button(
            btn_panel,
            text="Generate PDF (G)",
            command=self.generate_pdf_and_preview,
            bg="green",
            fg="white",
            width=17
        )
        btn_generate.pack(pady=5, anchor="n")

        btn_save = tk.Button(
            btn_panel,
            text="Save As... (S)",
            command=self.save_pdf_as,
            width=17
        )
        btn_save.pack(pady=5, anchor="n")

        btn_print = tk.Button(
            btn_panel,
            text="Open PDF (P)",
            command=self.print_pdf,
            bg="blue",
            fg="white",
            width=14
        )
        btn_print.pack(pady=5, anchor="n")

        btn_new = tk.Button(
            btn_panel,
            text="New Report",
            command=self.start_new_report,
            bg="#9c27b0",
            fg="white",
            width=14
        )
        btn_new.pack(pady=15, anchor="n")

        self.bind_all("<Control-g>", lambda e: self.generate_pdf_and_preview())
        self.bind_all("<Control-G>", lambda e: self.generate_pdf_and_preview())
        self.bind_all("<Control-s>", lambda e: self.save_pdf_as())
        self.bind_all("<Control-S>", lambda e: self.save_pdf_as())
        self.bind_all("<Control-p>", lambda e: self.print_pdf())
        self.bind_all("<Control-P>", lambda e: self.print_pdf())
        self.bind_all("<Escape>", lambda e: self.show_page(self.page3))

        self.preview_canvas.focus_set()

    def generate_pdf_and_preview(self):
        if not self.current_patient_id:
            messagebox.showerror("Error", "No patient selected.")
            return

        if not getattr(self, "preview_temp_pdf", None):
            tmp = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False)
            self.preview_temp_pdf = tmp.name
            tmp.close()

        try:
            generate_pdf_report(self.current_patient_id, self.preview_temp_pdf, self.current_report_date)
            self.preview_pdf_path = self.preview_temp_pdf
            self.preview_zoom = 1.0
            self.current_page_index = 0
            self.preview_pages = []
            self.load_all_pdf_pages()
            self.show_pdf_preview()
        except Exception as e:
            messagebox.showerror("Error", f"Failed to generate preview:\n{e}")

    def load_all_pdf_pages(self):
        if not self.preview_pdf_path:
            return
        try:
            doc = fitz.open(self.preview_pdf_path)
            self.preview_pages = []
            for page_num in range(len(doc)):
                page = doc[page_num]
                base_zoom = 1.4
                zoom_x = base_zoom * self.preview_zoom
                zoom_y = base_zoom * self.preview_zoom
                mat = fitz.Matrix(zoom_x, zoom_y)
                pix = page.get_pixmap(matrix=mat)
                img = PILImage.frombytes("RGB", [pix.width, pix.height], pix.samples)
                photo = ImageTk.PhotoImage(img)
                self.preview_pages.append({
                    'image': photo,
                    'width': pix.width,
                    'height': pix.height
                })
            doc.close()
            self.update_page_navigation()
        except Exception as e:
            messagebox.showerror("Error", f"Failed to load PDF pages:\n{e}")

    def update_page_navigation(self):
        total_pages = len(self.preview_pages)
        if total_pages == 0:
            self.page_nav_label.config(text="Page 0 of 0")
            self.btn_prev_page.config(state="disabled")
            self.btn_next_page.config(state="disabled")
            return

        current_page = self.current_page_index + 1
        self.page_nav_label.config(text=f"Page {current_page} of {total_pages}")

        self.btn_prev_page.config(state="normal" if self.current_page_index > 0 else "disabled")
        self.btn_next_page.config(state="normal" if self.current_page_index < total_pages - 1 else "disabled")

    def prev_preview_page(self):
        if self.current_page_index > 0:
            self.current_page_index -= 1
            self.show_pdf_preview()

    def next_preview_page(self):
        if self.current_page_index < len(self.preview_pages) - 1:
            self.current_page_index += 1
            self.show_pdf_preview()

    def show_pdf_preview(self):
        if not self.preview_pages or self.current_page_index >= len(self.preview_pages):
            return

        page_data = self.preview_pages[self.current_page_index]
        self.preview_image = page_data['image']
        img_w = page_data['width']
        img_h = page_data['height']

        self.preview_canvas.delete("all")
        self.preview_canvas.create_image(
            img_w // 2,
            img_h // 2,
            image=self.preview_image,
            anchor="center"
        )

        self.preview_canvas.config(scrollregion=(0, 0, img_w, img_h))
        self.update_page_navigation()

    def zoom_in(self):
        self.preview_zoom *= 1.2
        self.current_page_index = 0
        self.load_all_pdf_pages()
        self.show_pdf_preview()

    def zoom_out(self):
        self.preview_zoom /= 1.2
        if self.preview_zoom < 0.3:
            self.preview_zoom = 0.3
        self.current_page_index = 0
        self.load_all_pdf_pages()
        self.show_pdf_preview()

    def save_pdf_as(self):
        if not self.current_patient_id:
            messagebox.showerror("Error", "No patient selected.")
            return

        file_path = filedialog.asksaveasfilename(
            defaultextension=".pdf",
            filetypes=[("PDF files", "*.pdf"), ("All files", "*.*")],
            initialfile=f"Report_Patient_{self.current_patient_id}.pdf"
        )
        if not file_path:
            return

        try:
            generate_pdf_report(self.current_patient_id, file_path, self.current_report_date)
            messagebox.showinfo("Success", f"PDF report saved:\n{file_path}")
        except Exception as e:
            messagebox.showerror("Error", f"Failed to save PDF:\n{e}")

    def print_pdf(self):
        if not self.current_patient_id:
            messagebox.showerror("Error", "No patient selected.")
            return

        tmp = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False)
        path = tmp.name
        tmp.close()

        try:
            generate_pdf_report(self.current_patient_id, path, self.current_report_date)
            self.preview_pdf_path = path
        except Exception as e:
            messagebox.showerror("Error", f"Failed to generate PDF:\n{e}")
            return

        try:
            os.startfile(path)
        except OSError as e:
            messagebox.showerror(
                "Error",
                "Failed to open PDF in viewer:\n"
                f"{e}\n\n"
                "Try using the 'Save As...' button and opening the file manually."
            )

    def start_new_report(self):
        self.current_patient_id = None
        self.current_report_date = datetime.now().strftime("%d.%m.%Y")

        try:
            self.entry_name.delete(0, tk.END)
            self.entry_age_value.delete(0, tk.END)
            self.entry_age_value.insert(0, "0")
            self.gender_var.set("Male")
            self.entry_doctor.delete(0, tk.END)
            self.age_unit_var.set("Year")
            self.entry_date.delete(0, tk.END)
            self.entry_date.insert(0, self.current_report_date)
        except Exception:
            pass

        try:
            for var in getattr(self, "test_vars", {}).values():
                var.set(0)
        except Exception:
            pass

        try:
            for e in getattr(self, "result_entries", {}).values():
                e.delete(0, tk.END)
        except Exception:
            pass

        self.preview_temp_pdf = None
        self.preview_pdf_path = None
        self.preview_pages = []
        self.preview_image = None
        self.current_page_index = 0
        self.preview_zoom = 1.0

        self.lbl_info_p2.config(text="Patient ID: -")
        self.lbl_info_p3.config(text="Patient ID: -")
        self.lbl_info_p4.config(text="Patient ID: -")

        self.show_page(self.page1)


if __name__ == "__main__":
    init_db()
    app = PatientApp()
    app.mainloop()
