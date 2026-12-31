"""Generate fictional binary sample documents for the demo corpus."""

from __future__ import annotations

from pathlib import Path

from docx import Document
from openpyxl import Workbook
from PIL import Image, ImageDraw, ImageFont
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "data" / "samples"
FONT = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
DISCLAIMER = "Вымышленный документ для демонстрации. Не является документом реальной компании."


def main() -> None:
    SAMPLES.mkdir(parents=True, exist_ok=True)
    _write_docx()
    _write_xlsx()
    _write_pdf()
    _write_scan()
    print(f"Wrote binary samples to {SAMPLES}")


def _write_docx() -> None:
    document = Document()
    document.add_heading("Регламент командировок", level=1)
    document.add_paragraph("ООО «Ладога Сервис»")
    document.add_paragraph(DISCLAIMER)
    document.add_heading("Суточные", level=2)
    document.add_paragraph("Суточные по России составляют 700 рублей за каждые сутки командировки.")
    document.add_paragraph("Суточные при командировке за рубеж составляют 2500 рублей за каждые сутки.")
    document.add_heading("Проезд и проживание", level=2)
    document.add_paragraph("Авиабилеты приобретаются в эконом-классе.")
    document.add_paragraph("Стоимость гостиницы по России не должна превышать 6000 рублей за ночь.")
    document.add_heading("Отчётность", level=2)
    document.add_paragraph(
        "Авансовый отчёт и посадочные документы сдаются в бухгалтерию "
        "в течение 3 рабочих дней после возвращения из командировки."
    )
    document.save(SAMPLES / "02-reglament-komandirovok.docx")


def _write_xlsx() -> None:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Прайс"
    sheet.append(["Услуга", "Цена, руб.", "Срок"])
    sheet.append(["Пилот базы знаний, 2 недели", 45000, "10 рабочих дней"])
    sheet.append(["Внедрение базы знаний", 180000, "4 недели"])
    sheet.append(["Сопровождение, месяц", 25000, "ежемесячно"])
    sheet.append(["Обучение сотрудников, группа до 10 человек", 15000, "1 день"])
    sheet.append(["Доработка сценария ответа", 12000, "5 рабочих дней"])
    sheet.append([])
    sheet.append([DISCLAIMER, "", ""])
    workbook.save(SAMPLES / "03-prajs-list.xlsx")


def _write_pdf() -> None:
    pdfmetrics.registerFont(TTFont("DejaVu", str(FONT)))
    path = SAMPLES / "04-faq-klientov.pdf"
    pdf = canvas.Canvas(str(path), pagesize=(595, 842))
    pdf.setFont("DejaVu", 16)
    pdf.drawString(50, 790, "FAQ для клиентов")
    pdf.setFont("DejaVu", 11)
    lines_page_1 = [
        "ООО «Ладога Сервис»",
        DISCLAIMER,
        "",
        "Сколько длится пилот?",
        "Пилот базы знаний занимает 10 рабочих дней.",
        "",
        "Где хранятся документы?",
        "Документы и поисковый индекс хранятся на сервере заказчика.",
        "",
        "Используется ли OpenAI?",
        "Система не обращается к OpenAI и Azure. Можно подключить GigaChat,",
        "YandexGPT или локальную модель на своём сервере.",
    ]
    y = 750
    for line in lines_page_1:
        pdf.drawString(50, y, line)
        y -= 22
    pdf.showPage()
    pdf.setFont("DejaVu", 16)
    pdf.drawString(50, 790, "FAQ для клиентов — продолжение")
    pdf.setFont("DejaVu", 11)
    lines_page_2 = [
        "Какой график поддержки?",
        "Поддержка работает понедельник–пятница, с 9:00 до 18:00 по московскому времени.",
        "",
        "Будут ли ссылки на документы?",
        "Ответ ассистента всегда содержит ссылки на исходные документы.",
        "",
        "Что если ответа нет в документах?",
        "Если в документах нет ответа, ассистент отказывается отвечать и не выдумывает факты.",
    ]
    y = 750
    for line in lines_page_2:
        pdf.drawString(50, y, line)
        y -= 22
    pdf.save()


def _write_scan() -> None:
    image = Image.new("RGB", (1200, 700), "#f4efe4")
    draw = ImageDraw.Draw(image)
    title = ImageFont.truetype(str(FONT), 42)
    body = ImageFont.truetype(str(FONT), 28)
    draw.rectangle((40, 40, 1160, 660), outline="#1f4a38", width=3)
    draw.text((80, 80), "СЛУЖЕБНАЯ ЗАПИСКА", fill="#1d1914", font=title)
    lines = [
        "ООО «Ладога Сервис»",
        DISCLAIMER,
        "",
        "Офис работает с 9:00 до 18:00 по московскому времени.",
        "Парковка для сотрудников находится во дворе, места 1–12.",
        "Гостевые пропуска оформляет ресепшен до 17:30.",
    ]
    y = 170
    for line in lines:
        draw.text((80, y), line, fill="#1d1914", font=body)
        y += 50
    image.save(SAMPLES / "06-sluzhebnaya-zapiska-scan.png")


if __name__ == "__main__":
    main()
