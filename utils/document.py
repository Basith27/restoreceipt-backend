import fitz  # PyMuPDF
import io

def convert_pdf_to_image(pdf_path):
    """Converts the first page of a PDF to JPEG bytes."""
    doc = fitz.open(pdf_path)
    page = doc.load_page(0)
    pix = page.get_pixmap(matrix=fitz.Matrix(2, 2)) # Good quality
    return pix.tobytes("jpeg")

def get_document_bytes(file_path):
    """Determines if file is PDF or Image and returns bytes."""
    if file_path.lower().endswith(".pdf"):
        return convert_pdf_to_image(file_path)
    with open(file_path, "rb") as f:
        return f.read()