import docx


class ResumeParser:

    @staticmethod
    def extract_text(file_field) -> str:
        name = (getattr(file_field, "name", "") or "").lower()

        try:
            if name.endswith(".pdf"):
                return ResumeParser._extract_pdf(file_field)
            if name.endswith(".docx"):
                return ResumeParser._extract_docx(file_field)
            return ResumeParser._extract_plain(file_field)
        except Exception as exc:
            raise ValueError(f"Could not read resume file: {exc}") from exc

    @staticmethod
    def _extract_pdf(file_field) -> str:
        import pdfplumber

        file_field.open("rb")
        try:
            with pdfplumber.open(file_field) as pdf:
                text_parts = [page.extract_text() or "" for page in pdf.pages]
            return "\n".join(text_parts).strip()
        finally:
            file_field.close()

    @staticmethod
    def _extract_docx(file_field) -> str:
        file_field.open("rb")
        try:
            document = docx.Document(file_field)
            return "\n".join(p.text for p in document.paragraphs).strip()
        finally:
            file_field.close()

    @staticmethod
    def _extract_plain(file_field) -> str:
        file_field.open("rb")
        try:
            return file_field.read().decode("utf-8", errors="ignore").strip()
        finally:
            file_field.close()