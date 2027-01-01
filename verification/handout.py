"""Original two-page teaching fixture for the citation viewer."""
from reportlab.pdfgen.canvas import Canvas


def make_pdf(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    c = Canvas(str(path), pagesize=(440, 580), invariant=True)
    c.setTitle("Transactions and recovery")
    for n, (title, lines, steps, note) in enumerate([
        ("Atomicity", ["Atomicity guarantees that all changes in a", "transaction succeed together or none take effect."],
         ["Debit account A by $40.", "Credit account B by $40.", "Commit both writes together."],
         "If the credit fails, roll back the debit."),
        ("Durability", ["Durability means committed changes", "survive a crash."],
         ["Record the changes in the write-ahead log.", "Flush the commit record to durable storage.", "Replay changes during recovery."],
         "Recovery preserves the committed transfer.")
    ], 1):
        c.setFillColorRGB(.28, .23, .68)
        c.setFont("Helvetica-Bold", 11)
        c.drawString(32, 538, "DATABASE SYSTEMS     /     LECTURE 04")
        c.drawRightString(408, 538, f"0{n}")
        c.setStrokeColorRGB(.73, .71, .9)
        c.line(32, 520, 408, 520)
        c.setFillColorRGB(.08, .11, .2)
        c.setFont("Times-Bold", 38)
        c.drawString(32, 461, title)
        c.setFont("Helvetica", 15)
        for i, line in enumerate(lines):
            c.drawString(32, 420-i*22, line)
        c.setFillColorRGB(.94, .94, 1)
        c.roundRect(32, 183, 376, 165, 9, fill=1, stroke=0)
        c.setFillColorRGB(.25, .21, .61)
        c.setFont("Helvetica-Bold", 12)
        c.drawString(51, 317, "WORKED EXAMPLE    /    BANK TRANSFER")
        c.setFont("Helvetica", 14)
        for i, line in enumerate(steps, 1):
            c.drawString(51, 314-i*34, f"{i}.   {line}")
        c.setFillColorRGB(.08, .11, .2)
        c.setFont("Times-Italic", 18)
        c.drawString(32, 133, note)
        c.showPage()
    c.save()
