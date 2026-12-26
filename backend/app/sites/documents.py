import io
import json
from time import time

from pypdf import PdfReader
from pypdf.errors import PyPdfError

from app.support.knowledge import article_chunks

MAX_FILE_BYTES = 8 * 1024 * 1024
MAX_PDF_PAGES = 50
MAX_PDF_CHUNKS = 120


class InvalidPdf(Exception):
    pass


def extract_pdf(payload):
    if not payload.startswith(b"%PDF-"):
        raise InvalidPdf("Choose a PDF file.")
    try:
        reader = PdfReader(io.BytesIO(payload))
        if reader.is_encrypted:
            raise InvalidPdf("Password-protected PDFs are not supported.")
        if len(reader.pages) > MAX_PDF_PAGES:
            raise InvalidPdf(f"Upload a PDF with {MAX_PDF_PAGES} pages or fewer.")
        passages = []
        for page_number, page in enumerate(reader.pages, start=1):
            contents = page.get_contents()
            if contents and len(contents.get_data()) > 4 * 1024 * 1024:
                raise InvalidPdf("The PDF has a page with too much content.")
            passages.extend((page_number, chunk) for chunk in article_chunks(page.extract_text() or ""))
            if len(passages) > MAX_PDF_CHUNKS:
                raise InvalidPdf("The PDF contains too much text. Upload a shorter section.")
    except (PyPdfError, ValueError, TypeError, KeyError, RecursionError) as error:
        raise InvalidPdf("This PDF could not be read.") from error
    if not passages:
        raise InvalidPdf("No selectable text was found in this PDF.")
    return passages


class DocumentStore:
    def __init__(self, database):
        self.database = database

    def reserve(self, site_id, visitor, title, profile):
        hour = int(time()) // 3600
        with self.database.connection() as connection:
            connection.execute("SELECT id FROM indexed_sites WHERE id = %s FOR UPDATE", (site_id,))
            connection.execute("""
                DELETE FROM visitor_documents WHERE site_id = %s
                AND indexed_at IS NULL AND created_at < now() - interval '5 minutes'
            """, (site_id,))
            count = connection.execute("""
                SELECT count(*) AS total FROM visitor_documents WHERE site_id = %s AND visitor_digest = %s
            """, (site_id, visitor)).fetchone()
            if count["total"] >= 5:
                return "full", None
            allowed = connection.execute("""
                UPDATE indexed_sites SET upload_count = CASE WHEN upload_hour = %s THEN upload_count + 1 ELSE 1 END,
                    upload_hour = %s WHERE id = %s AND (upload_hour <> %s OR upload_count < 20)
                RETURNING id
            """, (hour, hour, site_id, hour)).fetchone()
            if not allowed:
                return "limited", None
            row = connection.execute("""
                INSERT INTO visitor_documents (site_id, visitor_digest, title, embedding_profile)
                VALUES (%s, %s, %s, %s) RETURNING id
            """, (site_id, visitor, title, profile)).fetchone()
            return "reserved", row["id"]

    def finish(self, document_id, chunks):
        with self.database.connection() as connection:
            document = connection.execute("""
                UPDATE visitor_documents SET indexed_at = now() WHERE id = %s RETURNING id, title
            """, (document_id,)).fetchone()
            if document is None:
                return None
            connection.cursor().executemany("""
                INSERT INTO visitor_document_chunks (document_id, page, excerpt, embedding)
                VALUES (%s, %s, %s, %s::public.vector)
            """, [(document_id, page, excerpt, json.dumps(vector)) for page, excerpt, vector in chunks])
            return document

    def list(self, site_id, visitor, profile):
        with self.database.connection() as connection:
            return connection.execute("""
                SELECT id, title, embedding_profile = %s AS ready FROM visitor_documents
                WHERE site_id = %s AND visitor_digest = %s AND indexed_at IS NOT NULL ORDER BY id
            """, (profile, site_id, visitor)).fetchall()

    def remove(self, site_id, visitor, document_id):
        with self.database.connection() as connection:
            return bool(connection.execute("""
                DELETE FROM visitor_documents WHERE site_id = %s AND visitor_digest = %s AND id = %s
            """, (site_id, visitor, document_id)).rowcount)
