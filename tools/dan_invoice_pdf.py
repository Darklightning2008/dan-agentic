"""Read one invoice PDF locally and report auditable extraction candidates."""
import re
from decimal import Decimal


def extract_invoice_pdf(data, check_cancelled, *, document_factory=None):
    if document_factory is None:
        try:
            import pymupdf
        except ImportError as error:
            raise RuntimeError("Install PyMuPDF to extract invoice PDFs. Scanned pages also need local Tesseract.") from error
        document_factory = lambda: pymupdf.open(stream=data, filetype="pdf")
    totals = []
    scanned = []
    with document_factory() as document:
        if len(document) > 10:
            raise ValueError("Select one invoice PDF of up to 10 pages.")
        for page_number, page in enumerate(document, 1):
            check_cancelled()
            text = page.get_text()
            if not text.strip():
                if page.rect.width * page.rect.height > 2_000_000:
                    raise ValueError("The scanned page dimensions are too large for the OCR limit.")
                try:
                    text = page.get_text(textpage=page.get_textpage_ocr(language="eng", dpi=150, full=True))
                except (RuntimeError, OSError) as error:
                    raise RuntimeError(f"Local OCR failed on page {page_number}. Check that Tesseract and English data are installed.") from error
                scanned.append(page_number)
            for line_number, line in enumerate(text.splitlines(), 1):
                match = re.fullmatch(
                    r"\s*(?:invoice total|grand total|total invoice amount)\s*[: ]\s*(?:(USD|AED|INR|EUR|GBP)\s+)?"
                    r"(\d{1,12}(?:\.\d{2})?|\d{1,3}(?:,\d{3})+\.\d{2})\s*", line, re.I)
                if match:
                    totals.append((page_number, line_number, match[1] or "", Decimal(match[2].replace(",", ""))))
    if len(totals) != 1:
        raise ValueError("The PDF does not have exactly one clearly labelled invoice total. Review it manually.")
    page, line, currency, value = totals[0]
    unit = f" {currency.upper()}" if currency else " (currency unspecified)"
    return {"message": f"PDF extraction candidate: {value:,.2f}{unit}, page {page}, extracted line {line}. "
                       f"{'Local OCR was used. ' if scanned else ''}"
                       "Compare this figure with the invoice before using it. Payment status and overdue balance are unknown.",
            "has_reminder": False, "customer_contact": None}
