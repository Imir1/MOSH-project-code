import csv
import random
import os
import shutil
import sqlite3
import matplotlib.pyplot as plt
import fpdf
from fpdf import FPDF
from fpdf.enums import XPos, YPos
from datetime import datetime

# ПРОВЕРКА БИБЛИОТЕКИ
try:
    if not hasattr(fpdf, "__version__") or int(fpdf.__version__.split('.')[0]) < 2:
        print("Предупреждение: Возможно, используется старая библиотека fpdf. Рекомендуется fpdf2.")
except Exception:
    pass

# --- КОНСТАНТЫ ИЗ ТЗ ---
QUOTAS = {"ПМ": 40, "ИВТ": 50, "ИТСС": 30, "ИБ": 20}
DATES = ["01.08", "02.08", "03.08", "04.08"]
T8 = {
    "01.08": {"ПМ": 60, "ИВТ": 100, "ИТСС": 50, "ИБ": 70},
    "02.08": {"ПМ": 380, "ИВТ": 370, "ИТСС": 350, "ИБ": 260},
    "03.08": {"ПМ": 1000, "ИВТ": 1150, "ИТСС": 1050, "ИБ": 800},
    "04.08": {"ПМ": 1240, "ИВТ": 1390, "ИТСС": 1240, "ИБ": 1190}
}

CSV_DIR, REPORTS_DIR, DB_NAME = "competition_lists", "reports", "admission.db"
FONT_REG, FONT_BOLD = "DejaVuSans.ttf", "DejaVuSans-Bold.ttf"


class PDFReport(FPDF):
    def header(self):
        if hasattr(self, 'font_family'):
            self.set_font('DejaVu', 'B', 14)
            self.cell(0, 10, 'МОСКОВСКАЯ ПРЕДПРОФЕССИОНАЛЬНАЯ ОЛИМПИАДА ШКОЛЬНИКОВ', align='C', new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            self.set_font('DejaVu', 'B', 11)
            self.cell(0, 7, 'Профиль «Информационные технологии»', align='C', new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            self.cell(0, 7, 'Командный кейс № 3 «Анализ поступления»', align='C', new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            self.ln(5)


def get_trend_params(op, date):
    """Настройка трендов баллов и согласий"""
    base, chance = 150, 0.7
    if date == "01.08":
        base, chance = 130, 0.0  # Вероятность согласия 0% -> Списки будут пустыми
    elif date == "02.08":
        base = 210 if op in ["ИТСС", "ИБ"] else 190
        chance = 0.6
    elif date == "03.08":
        if op in ["ПМ", "ИВТ"]:
            base, chance = 265, 0.95
        else:
            base, chance = 140, 0.3
    elif date == "04.08":
        ranks = {"ПМ": 280, "ИБ": 250, "ИВТ": 220, "ИТСС": 190}
        base, chance = ranks[op], 0.98
    return base, chance


def main():
    # Удаление старых файлов кэша шрифтов
    for file in os.listdir('.'):
        if file.endswith(".pkl"): os.remove(file)

    if not os.path.exists(FONT_REG):
        print(f"Ошибка: положите файл {FONT_REG} в папку со скриптом!")
        return

    # Очистка среды
    for d in [CSV_DIR, REPORTS_DIR]:
        if os.path.exists(d): shutil.rmtree(d)
        os.makedirs(d)
    if os.path.exists(DB_NAME): os.remove(DB_NAME)

    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute('''CREATE TABLE applicants (id INT, has_consent INT, priority INT, 
                      phys INT, rus INT, math INT, ach INT, total INT, prog TEXT, date_rec TEXT)''')

    prev_ids, registry, pass_history = {op: set() for op in QUOTAS}, {}, {op: [] for op in QUOTAS}

    for d_idx, date in enumerate(DATES):
        print(f"Обработка даты: {date}")
        day_uids = {op: set() for op in QUOTAS}
        for op in QUOTAS:
            if prev_ids[op]:
                keep = random.uniform(0.9, 0.95)
                day_uids[op] = set(random.sample(list(prev_ids[op]), int(len(prev_ids[op]) * keep)))
            while len(day_uids[op]) < T8[date][op]:
                uid = random.randint(100000, 999999)
                day_uids[op].add(uid)
                if random.random() < 0.3:
                    other = random.choice(list(QUOTAS.keys()))
                    if len(day_uids[other]) < T8[date][other]: day_uids[other].add(uid)

        for op in QUOTAS:
            final_ids = list(day_uids[op])[:T8[date][op]]
            prev_ids[op] = set(final_ids)
            rows = []
            for uid in final_ids:
                if uid not in registry:
                    base, _ = get_trend_params(op, date)
                    total = min(max(base + random.randint(-15, 25), 120), 310)
                    ach = random.randint(0, 10)
                    rem = total - ach
                    s = [rem // 3, rem // 3, total - ach - (rem // 3) * 2]
                    registry[uid] = [uid, 0, random.randint(1, 4), *s, ach, total]

                _, ch = get_trend_params(op, date)
                registry[uid][1] = 1 if random.random() < ch else 0
                rows.append(registry[uid])

            with open(os.path.join(CSV_DIR, f"{op}_{date.replace('.', '_')}.csv"), 'w', newline='', encoding='utf-8') as f:
                csv.writer(f, delimiter=';').writerows( [['ID', 'HasConsent', 'Priority', 'Phys', 'Rus', 'Math', 'Ach', 'Total']] + rows)
            cursor.executemany('INSERT INTO applicants VALUES (?,?,?,?,?,?,?,?,?,?)',  [tuple(r) + (op, date) for r in rows])
        conn.commit()

        # Расчет зачисления
        cursor.execute("SELECT id, prog, priority, total, math FROM applicants WHERE date_rec=? AND has_consent=1",
                       (date,))
        candidates = sorted(cursor.fetchall(), key=lambda x: (-x[3], -x[4]))
        enrolled, enrolled_ids, prio_stats = {op: [] for op in QUOTAS}, set(), {op: {p: 0 for p in range(1, 5)} for op in QUOTAS}

        for p in range(1, 5):
            for c in candidates:
                if c[2] == p and c[0] not in enrolled_ids and len(enrolled[c[1]]) < QUOTAS[c[1]]:
                    enrolled[c[1]].append(c)
                    enrolled_ids.add(c[0])
                    prio_stats[c[1]][p] += 1

        # Создание PDF
        pdf = PDFReport()
        pdf.add_font('DejaVu', '', FONT_REG)
        pdf.add_font('DejaVu', 'B', FONT_BOLD)
        pdf.add_page()
        pdf.set_font("DejaVu", "", 10)
        pdf.cell(0, 10, f"Дата отчета: {date}.2026 | {datetime.now().strftime('%H:%M')}", align='R', new_x=XPos.LMARGIN, new_y=YPos.NEXT)

        pdf.set_font("DejaVu", "B", 10)
        pdf.cell(0, 8, "Проходные баллы на текущую дату:", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        scores_line = []
        for op in QUOTAS:
            s = enrolled[op][-1][3] if len(enrolled[op]) >= QUOTAS[op] else 0
            pass_history[op].append(s)
            scores_line.append(f"{op}: {s if s > 0 else 'НЕДОБОР'}")
        pdf.set_font("DejaVu", "", 9)
        pdf.cell(0, 8, " | ".join(scores_line), align='C', new_x=XPos.LMARGIN, new_y=YPos.NEXT)

        plt.figure(figsize=(6, 3))
        for op in QUOTAS: plt.plot(DATES[:d_idx + 1], pass_history[op], marker='o', label=op)
        plt.title("Динамика проходного балла")
        plt.grid(True, alpha=0.3)
        plt.legend(prop={'size': 7})
        img = f"plot_{date}.png"
        plt.savefig(img)
        plt.close()
        pdf.image(img, x=40, w=130)
        pdf.ln(5)

        pdf.set_font("DejaVu", "B", 10)
        pdf.cell(0, 8, "Списки зачисленных:", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.set_font("DejaVu", "", 7)
        for op in QUOTAS:
            txt = f"{op}: " + (", ".join([f"{x[0]}({x[3]})" for x in enrolled[op]]) if enrolled[op] else "СПИСОК ПУСТ (НЕДОБОР)")
            pdf.multi_cell(190, 4, txt)
            pdf.ln(1)

        # Таблица статистики
        pdf.add_page()
        pdf.set_font("DejaVu", "B", 11)
        pdf.cell(0, 10, "Статистика по программам:", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        cols = [75, 28, 28, 28, 28]
        for i, h in enumerate(["Показатель", "ПМ", "ИВТ", "ИТСС", "ИБ"]): pdf.cell(cols[i], 8, h, 1, align='C')
        pdf.ln()
        pdf.set_font("DejaVu", "", 8)

        for label, data in [("Общее кол-во заявлений", T8[date]), ("Количество мест", QUOTAS)]:
            pdf.cell(cols[0], 7, label, 1)
            for op in QUOTAS: pdf.cell(cols[1], 7, str(data[op]), 1, align='C')
            pdf.ln()
        for p in range(1, 5):
            pdf.cell(cols[0], 7, f"Заявки {p}-го приоритета", 1)
            for op in QUOTAS:
                cursor.execute("SELECT COUNT(*) FROM applicants WHERE date_rec=? AND prog=? AND priority=?", (date, op, p))
                pdf.cell(cols[1], 7, str(cursor.fetchone()[0]), 1, align='C')
            pdf.ln()
        for p in range(1, 5):
            pdf.cell(cols[0], 7, f"Зачислено {p}-го приоритета", 1)
            for op in QUOTAS: pdf.cell(cols[1], 7, str(prio_stats[op][p]), 1, align='C')
            pdf.ln()

        pdf.output(os.path.join(REPORTS_DIR, f"Report_{date.replace('.', '_')}.pdf"))
        if os.path.exists(img): os.remove(img)

    conn.close()


if __name__ == "__main__":
    main()
