import os
import openpyxl
from openpyxl.styles import Font, Alignment
import xlrd
import xlwt
from docx import Document
from database import db

DAY_MAP = {
    "1": 1, "пн": 1, "понедельник": 1,
    "2": 2, "вт": 2, "вторник": 2,
    "3": 3, "ср": 3, "среда": 3,
    "4": 4, "чт": 4, "четверг": 4,
    "5": 5, "пт": 5, "пятница": 5,
    "6": 6, "сб": 6, "суббота": 6,
}

DAY_NAMES_EXPORT = {
    1: "Понедельник",
    2: "Вторник",
    3: "Среда",
    4: "Четверг",
    5: "Пятница",
    6: "Суббота",
}

HEADERS = ["Класс", "День недели", "№ урока", "Предмет", "Учитель", "Кабинет"]


def _parse_day(val) -> int | None:
    s = str(val).strip().lower()
    if s.endswith(".0"):
        s = s[:-2]
    return DAY_MAP.get(s)


def _parse_lesson_num(val) -> int | None:
    try:
        num = int(float(str(val).strip()))
        return num if 1 <= num <= 10 else None
    except (ValueError, TypeError):
        return None


async def import_schedule_file(file_path: str) -> tuple[int, list[str]]:
    ext = os.path.splitext(file_path)[1].lower()
    raw_rows: list[list[str]] = []

    if ext == ".xlsx":
        wb = openpyxl.load_workbook(file_path, data_only=True)
        ws = wb.active
        for row in ws.iter_rows(values_only=True):
            raw_rows.append(["" if v is None else str(v).strip() for v in row])
        wb.close()

    elif ext == ".xls":
        wb = xlrd.open_workbook(file_path)
        sheet = wb.sheet_by_index(0)
        for r_idx in range(sheet.nrows):
            row_vals = []
            for c_idx in range(sheet.ncols):
                val = sheet.cell_value(r_idx, c_idx)
                row_vals.append("" if val is None else str(val).strip())
            raw_rows.append(row_vals)

    elif ext == ".docx":
        doc = Document(file_path)
        for table in doc.tables:
            for row in table.rows:
                raw_rows.append([cell.text.strip() for cell in row.cells])
    else:
        return 0, [f"Неподдерживаемый формат: {ext}"]

    imported = 0
    errors: list[str] = []

    for idx, row in enumerate(raw_rows, start=1):
        if not any(row):
            continue
        if len(row) < 4:
            errors.append(f"Строка {idx}: меньше 4 столбцов.")
            continue

        # Пропуск шапки таблицы
        if row[0].lower() in ("класс", "class"):
            continue

        class_name = row[0].strip()
        day_num = _parse_day(row[1])
        lesson_num = _parse_lesson_num(row[2])
        subject = row[3].strip()
        teacher = row[4].strip() if len(row) > 4 else ""
        room = row[5].strip() if len(row) > 5 else ""

        if not class_name or day_num is None or lesson_num is None or not subject:
            errors.append(f"Строка {idx}: некорректные данные ({row[:4]}).")
            continue

        class_id = await db.get_or_create_class(class_name)
        await db.upsert_lesson(class_id, day_num, lesson_num, subject, teacher, room)
        imported += 1

    return imported, errors


def create_template_xlsx(out_path: str) -> str:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Шаблон расписания"
    ws.append(HEADERS)

    for cell in ws[1]:
        cell.font = Font(bold=True)
        cell.alignment = Alignment(horizontal="center")

    examples = [
        ["9А", "Понедельник", 1, "Математика", "Иванова И.И.", "204"],
        ["9А", "Понедельник", 2, "Русский язык", "Петрова А.С.", "105"],
        ["9А", "Вторник", 1, "Физика", "Сидоров В.П.", "308"],
    ]
    for ex in examples:
        ws.append(ex)

    for col in ws.columns:
        max_len = max(len(str(c.value or "")) for c in col)
        ws.column_dimensions[col[0].column_letter].width = max_len + 4

    wb.save(out_path)
    return out_path


async def export_schedule_file(out_dir: str, fmt: str, class_id: int | None = None) -> str:
    rows = await db.get_export_rows(class_id)
    suffix = f"class_{class_id}" if class_id else "all_school"
    filename = f"schedule_{suffix}.{fmt}"
    out_path = os.path.join(out_dir, filename)

    data_rows = [
        [
            r["class_name"],
            DAY_NAMES_EXPORT.get(r["day_of_week"], str(r["day_of_week"])),
            r["lesson_number"],
            r["subject"],
            r["teacher"],
            r["room"],
        ]
        for r in rows
    ]

    if fmt == "xlsx":
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Расписание"
        ws.append(HEADERS)
        for cell in ws[1]:
            cell.font = Font(bold=True)
        for dr in data_rows:
            ws.append(dr)
        for col in ws.columns:
            max_len = max(len(str(c.value or "")) for c in col)
            ws.column_dimensions[col[0].column_letter].width = max_len + 4
        wb.save(out_path)

    elif fmt == "xls":
        wb = xlwt.Workbook(encoding="utf-8")
        ws = wb.add_sheet("Расписание")
        bold = xlwt.easyxf("font: bold on")
        for c_idx, h in enumerate(HEADERS):
            ws.write(0, c_idx, h, bold)
        for r_idx, dr in enumerate(data_rows, start=1):
            for c_idx, val in enumerate(dr):
                ws.write(r_idx, c_idx, val)
        wb.save(out_path)

    elif fmt == "docx":
        doc = Document()
        doc.add_heading("Расписание занятий — Школа №38", level=1)
        table = doc.add_table(rows=1, cols=len(HEADERS))
        table.style = "Table Grid"
        hdr_cells = table.rows[0].cells
        for i, h in enumerate(HEADERS):
            hdr_cells[i].text = h
            for p in hdr_cells[i].paragraphs:
                for run in p.runs:
                    run.bold = True

        for dr in data_rows:
            row_cells = table.add_row().cells
            for i, val in enumerate(dr):
                row_cells[i].text = str(val)
        doc.save(out_path)

    else:
        raise ValueError(f"Неизвестный формат: {fmt}")

    return out_path
