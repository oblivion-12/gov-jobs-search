from reportlab.pdfgen import canvas

LINES = [
    "GOVERNMENT OF INDIA - STAFF SELECTION BOARD",
    "Advertisement No. 12/2026 dated 25-11-2026",
    "Recruitment of Assistant Section Officer",
    "Total No. of Posts: 450",
    "Category-wise vacancies: UR - 184  SC - 68  ST - 34  OBC - 119  EWS - 45  PwBD - 18",
    "Essential Qualification: Bachelor's degree in any discipline from a recognised university.",
    "Age Limit: 18 to 30 years as on 01-01-2027. Relaxation for SC/ST 5 years, OBC 3 years.",
    "Opening date of online application: 01-12-2026",
    "Last date for receipt of online application: 31-12-2026 (23:59 hrs)",
]


def make(path):
    c = canvas.Canvas(str(path))
    y = 800
    for line in LINES:
        c.drawString(40, y, line)
        y -= 20
    c.save()
