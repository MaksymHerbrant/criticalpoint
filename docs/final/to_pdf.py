"""docx → pdf через LibreOffice з оновленням змісту (поля TOC).

    python docs/final/to_pdf.py "docs/final/CriticalPoint - звіт.docx"
"""
import subprocess
import sys
import time
from pathlib import Path

import uno
from com.sun.star.beans import PropertyValue


def prop(name, value):
    p = PropertyValue()
    p.Name, p.Value = name, value
    return p


def main(src):
    src = Path(src).resolve()
    out = src.with_suffix(".pdf")
    office = subprocess.Popen(["soffice", "--headless", "--invisible", "--norestore",
                               "--accept=socket,host=127.0.0.1,port=2083;urp;"])
    try:
        local = uno.getComponentContext()
        resolver = local.ServiceManager.createInstanceWithContext("com.sun.star.bridge.UnoUrlResolver", local)
        for _ in range(60):
            try:
                ctx = resolver.resolve("uno:socket,host=127.0.0.1,port=2083;urp;StarOffice.ComponentContext")
                break
            except Exception:
                time.sleep(0.5)
        desktop = ctx.ServiceManager.createInstanceWithContext("com.sun.star.frame.Desktop", ctx)
        doc = desktop.loadComponentFromURL(src.as_uri(), "_blank", 0, (prop("Hidden", True),))
        for _ in range(2):  # двічі: номери сторінок змінюються після вставки змісту
            indexes = doc.getDocumentIndexes()
            for i in range(indexes.getCount()):
                indexes.getByIndex(i).update()
            doc.refresh()
        doc.storeToURL(out.as_uri(), (prop("FilterName", "writer_pdf_Export"),))
        doc.close(True)
        print(out)
    finally:
        office.terminate()


if __name__ == "__main__":
    main(sys.argv[1])
