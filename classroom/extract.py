"""One-shot converter. Runs in a resource-limited child with no environment secrets."""

import io
import json
import re
import resource
import sys
import zipfile

from defusedxml.ElementTree import fromstring


def convert(ext, data):
    if ext == "txt":
        return data.decode("utf-8-sig")
    if ext == "docx":
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            xml = z.getinfo("word/document.xml")
            if xml.file_size > 8000000:
                raise ValueError()
            root = fromstring(z.read(xml))
        ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        lines = []
        for p in root.iter(ns + "p"):
            s = "".join(t.text or "" for t in p.iter(ns + "t")).strip()
            style = p.find(ns + "pPr/" + ns + "pStyle")
            heading = style is not None and style.get(ns + "val", "").lower() in (
                "heading1",
                "heading2",
            )
            if s:
                lines.append(("# " if heading else "") + s)
        return "\n\n".join(lines)
    if ext == "pdf":
        from pypdf import PdfReader

        pdf = PdfReader(io.BytesIO(data))
        if pdf.is_encrypted or len(pdf.pages) > 60:
            raise ValueError()
        result = []
        for n, page in enumerate(pdf.pages, 1):
            txt = page.extract_text().strip()
            if not txt or len(re.findall(r"\w", txt)) < 4:
                return None
            result.append("# Page " + str(n) + "\n" + txt)
        return "\n\n".join(result)
    raise ValueError()


if __name__ == "__main__":
    resource.setrlimit(resource.RLIMIT_AS, (512 * 1024 * 1024,) * 2)
    resource.setrlimit(resource.RLIMIT_CPU, (9, 10))
    try:
        text = convert(sys.argv[1], sys.stdin.buffer.read(5000001))
        if not text or not text.strip():
            print(
                json.dumps(
                    {
                        "error": "A page has no readable text. Run optical character recognition (OCR), check the result, then paste the text."
                    }
                )
            )
        elif len(text) > 120000 or "\x00" in text:
            print(
                json.dumps(
                    {
                        "error": "Split this document into smaller, clean text files of up to 120,000 characters."
                    }
                )
            )
        else:
            print(json.dumps({"text": text}))
    except Exception:
        sys.exit(1)
