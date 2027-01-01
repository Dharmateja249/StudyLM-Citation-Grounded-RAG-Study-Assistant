"""Original two-page teaching fixture for the citation viewer."""
import pymupdf


def make_pdf(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    pages = [
        ("Atomicity", ["Atomicity guarantees that all changes in a", "transaction succeed together or none take effect."],
         ["Debit account A by $40.", "Credit account B by $40.", "Commit both writes together."],
         "If the credit fails, roll back the debit."),
        ("Durability", ["Durability means committed changes", "survive a crash."],
         ["Record the changes in the write-ahead log.", "Flush the commit record to durable storage.", "Replay changes during recovery."],
         "Recovery preserves the committed transfer.")
    ]
    with pymupdf.open() as document:
        document.set_metadata({"title": "Transactions and recovery"})
        for n, (title, lines, steps, note) in enumerate(pages, 1):
            page = document.new_page(width=440, height=580)
            purple = (.28, .23, .68)
            ink = (.08, .11, .2)
            page.insert_text((32, 42), "DATABASE SYSTEMS     /     LECTURE 04",
                             fontname="hebo", fontsize=11, color=purple)
            number = f"{n:02}"
            x = 408 - pymupdf.get_text_length(number, fontname="hebo", fontsize=11)
            page.insert_text((x, 42), number, fontname="hebo", fontsize=11, color=purple)
            page.draw_line((32, 60), (408, 60), color=(.73, .71, .9))
            page.insert_text((32, 119), title, fontname="tibo", fontsize=38, color=ink)
            for i, line in enumerate(lines):
                page.insert_text((32, 160 + i * 22), line, fontsize=15, color=ink)
            page.draw_rect((32, 232, 408, 397), fill=(.94, .94, 1), color=None, radius=.055)
            page.insert_text((51, 263), "WORKED EXAMPLE    /    BANK TRANSFER",
                             fontname="hebo", fontsize=12, color=(.25, .21, .61))
            for i, line in enumerate(steps, 1):
                page.insert_text((51, 266 + i * 34), f"{i}.   {line}",
                                 fontsize=14, color=(.25, .21, .61))
            page.insert_text((32, 447), note, fontname="tiit", fontsize=18, color=ink)
        path.write_bytes(document.tobytes(no_new_id=True, deflate=True))
