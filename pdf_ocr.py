"""
OCR & PDF Parsing Module
استخراج النص من PDF (نصي أو صور) مع الهيكل
"""
import io
import re
from typing import List, Dict, Optional, Tuple
from pathlib import Path
import PyPDF2
import pdfplumber
from pdf2image import convert_from_bytes
from PIL import Image
import pytesseract

# Google Cloud Document AI
try:
    from google.cloud import documentai_v1 as documentai
    GOOGLE_AVAILABLE = True
except ImportError:
    GOOGLE_AVAILABLE = False

# Azure AI Form Recognizer
try:
    from azure.ai.formrecognizer import DocumentAnalysisClient
    from azure.core.credentials import AzureKeyCredential
    AZURE_AVAILABLE = True
except ImportError:
    AZURE_AVAILABLE = False

from pdf_config import settings


class PDFDocument:
    """بنية المستند المستخرج"""
    def __init__(self):
        self.pages: List[Dict] = []  # [{page_num, text, sections, tables}]
        self.total_pages: int = 0
        self.metadata: Dict = {}
        self.ocr_used: bool = False


class OCREngine:
    """محرك OCR مع Google Doc AI و Fallbacks"""
    
    def __init__(self):
        self.google_client = None
        self.azure_client = None
        
        # Initialize Google Doc AI
        if GOOGLE_AVAILABLE and settings.GOOGLE_PROJECT_ID and settings.GOOGLE_DOC_AI_PROCESSOR_ID:
            try:
                self.google_client = documentai.DocumentProcessorServiceClient()
                print("✅ Google Document AI initialized")
            except Exception as e:
                print(f"⚠️ Google Document AI failed: {e}")
        
        # Initialize Azure (fallback)
        if AZURE_AVAILABLE and settings.AZURE_FORM_RECOGNIZER_ENDPOINT and settings.AZURE_FORM_RECOGNIZER_KEY:
            try:
                self.azure_client = DocumentAnalysisClient(
                    endpoint=settings.AZURE_FORM_RECOGNIZER_ENDPOINT,
                    credential=AzureKeyCredential(settings.AZURE_FORM_RECOGNIZER_KEY)
                )
                print("✅ Azure Form Recognizer initialized")
            except Exception as e:
                print(f"⚠️ Azure Form Recognizer failed: {e}")
    
    def detect_pdf_type(self, pdf_bytes: bytes) -> Tuple[bool, int]:
        """
        يحدد نوع PDF: نصي أم صور/سكان
        Returns: (is_text_based, num_pages)
        """
        try:
            pdf_reader = PyPDF2.PdfReader(io.BytesIO(pdf_bytes))
            num_pages = len(pdf_reader.pages)
            
            # فحص أول 3 صفحات
            text_chars = 0
            pages_to_check = min(3, num_pages)
            
            for i in range(pages_to_check):
                page_text = pdf_reader.pages[i].extract_text()
                text_chars += len(page_text.strip())
            
            # إذا كان فيه أكثر من 100 حرف في أول 3 صفحات، يعتبر نصي
            is_text_based = text_chars > 100
            
            return is_text_based, num_pages
        except Exception as e:
            print(f"❌ PDF detection error: {e}")
            return False, 0
    
    def extract_text_based_pdf(self, pdf_bytes: bytes) -> PDFDocument:
        """استخراج نص من PDF نصي باستخدام pdfplumber"""
        doc = PDFDocument()
        
        try:
            with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
                doc.total_pages = len(pdf.pages)
                
                for page_num, page in enumerate(pdf.pages, start=1):
                    # استخراج النص
                    text = page.extract_text() or ""
                    
                    # استخراج الجداول
                    tables = []
                    page_tables = page.extract_tables()
                    if page_tables:
                        for table in page_tables:
                            # تحويل الجدول إلى Markdown
                            table_md = self._table_to_markdown(table)
                            tables.append({
                                "content": table_md,
                                "rows": len(table),
                                "cols": len(table[0]) if table else 0
                            })
                    
                    # تحليل العناوين (بناءً على حجم الخط - تقريبي)
                    sections = self._detect_sections(text)
                    
                    doc.pages.append({
                        "page_num": page_num,
                        "text": text,
                        "sections": sections,
                        "tables": tables
                    })
                
                doc.ocr_used = False
                return doc
        
        except Exception as e:
            print(f"❌ Text extraction error: {e}")
            raise
    
    def extract_with_google_docai(self, pdf_bytes: bytes) -> PDFDocument:
        """استخراج باستخدام Google Document AI (OCR + Layout)"""
        if not self.google_client:
            raise Exception("Google Document AI not available")
        
        doc = PDFDocument()
        
        try:
            # إعداد الطلب
            name = f"projects/{settings.GOOGLE_PROJECT_ID}/locations/{settings.GOOGLE_DOC_AI_LOCATION}/processors/{settings.GOOGLE_DOC_AI_PROCESSOR_ID}"
            
            raw_document = documentai.RawDocument(
                content=pdf_bytes,
                mime_type="application/pdf"
            )
            
            request = documentai.ProcessRequest(
                name=name,
                raw_document=raw_document
            )
            
            # معالجة المستند
            result = self.google_client.process_document(request=request)
            document = result.document
            
            # استخراج النص والهيكل
            doc.total_pages = len(document.pages)
            
            for page_num, page in enumerate(document.pages, start=1):
                # استخراج النص
                text_segments = []
                for paragraph in page.paragraphs:
                    para_text = self._get_text(document.text, paragraph.layout.text_anchor)
                    text_segments.append(para_text)
                
                page_text = "\n".join(text_segments)
                
                # استخراج الجداول
                tables = []
                for table in page.tables:
                    table_data = self._extract_google_table(document.text, table)
                    table_md = self._table_to_markdown(table_data)
                    tables.append({
                        "content": table_md,
                        "rows": len(table_data),
                        "cols": len(table_data[0]) if table_data else 0
                    })
                
                # العناوين من blocks
                sections = []
                for block in page.blocks:
                    block_text = self._get_text(document.text, block.layout.text_anchor)
                    if len(block_text) < 100 and len(block_text) > 5:  # محتمل عنوان
                        sections.append(block_text.strip())
                
                doc.pages.append({
                    "page_num": page_num,
                    "text": page_text,
                    "sections": sections,
                    "tables": tables
                })
            
            doc.ocr_used = True
            return doc
        
        except Exception as e:
            print(f"❌ Google Doc AI error: {e}")
            raise
    
    def extract_with_azure(self, pdf_bytes: bytes) -> PDFDocument:
        """استخراج باستخدام Azure Form Recognizer (Fallback OCR)"""
        if not self.azure_client:
            raise Exception("Azure Form Recognizer not available")
        
        doc = PDFDocument()
        
        try:
            # بدء التحليل
            poller = self.azure_client.begin_analyze_document(
                "prebuilt-read", pdf_bytes
            )
            result = poller.result()
            
            # تنظيم حسب الصفحات
            pages_dict = {}
            for page in result.pages:
                page_num = page.page_number
                pages_dict[page_num] = {
                    "page_num": page_num,
                    "text": "",
                    "sections": [],
                    "tables": []
                }
            
            # استخراج النص
            for paragraph in result.paragraphs:
                page_num = paragraph.bounding_regions[0].page_number
                if page_num in pages_dict:
                    pages_dict[page_num]["text"] += paragraph.content + "\n"
            
            # استخراج الجداول
            for table in result.tables:
                page_num = table.bounding_regions[0].page_number
                table_data = self._extract_azure_table(table)
                table_md = self._table_to_markdown(table_data)
                
                if page_num in pages_dict:
                    pages_dict[page_num]["tables"].append({
                        "content": table_md,
                        "rows": table.row_count,
                        "cols": table.column_count
                    })
            
            # ترتيب الصفحات
            doc.pages = [pages_dict[i] for i in sorted(pages_dict.keys())]
            doc.total_pages = len(doc.pages)
            doc.ocr_used = True
            
            return doc
        
        except Exception as e:
            print(f"❌ Azure OCR error: {e}")
            raise
    
    def extract_with_tesseract(self, pdf_bytes: bytes) -> PDFDocument:
        """استخراج باستخدام Tesseract OCR (Fallback محلي)"""
        doc = PDFDocument()
        
        try:
            # تحويل PDF إلى صور
            images = convert_from_bytes(pdf_bytes, dpi=300)
            doc.total_pages = len(images)
            
            for page_num, image in enumerate(images, start=1):
                # OCR باستخدام Tesseract مع اللغة العربية
                text = pytesseract.image_to_string(
                    image,
                    lang='ara+eng',  # عربي + إنجليزي
                    config='--psm 6'  # وضع كتلة نصية موحدة
                )
                
                # تنظيف النص
                text = self._clean_arabic_text(text)
                
                doc.pages.append({
                    "page_num": page_num,
                    "text": text,
                    "sections": [],
                    "tables": []
                })
            
            doc.ocr_used = True
            return doc
        
        except Exception as e:
            print(f"❌ Tesseract OCR error: {e}")
            raise
    
    def process_pdf(self, pdf_bytes: bytes, force_ocr: bool = False) -> PDFDocument:
        """
        معالجة PDF الرئيسية مع اختيار أفضل طريقة
        """
        # 1. تحديد نوع PDF
        is_text_based, num_pages = self.detect_pdf_type(pdf_bytes)
        
        print(f"📄 PDF: {num_pages} pages, text-based={is_text_based}, force_ocr={force_ocr}")
        
        # 2. اختيار طريقة الاستخراج
        if is_text_based and not force_ocr:
            print("📝 Using text extraction...")
            return self.extract_text_based_pdf(pdf_bytes)
        
        # 3. محاولة OCR
        print("🔍 Using OCR...")
        
        # محاولة Google Doc AI أولاً
        if self.google_client:
            try:
                print("  → Trying Google Document AI...")
                return self.extract_with_google_docai(pdf_bytes)
            except Exception as e:
                print(f"  ❌ Google failed: {e}")
        
        # محاولة Azure ثانياً
        if self.azure_client:
            try:
                print("  → Trying Azure Form Recognizer...")
                return self.extract_with_azure(pdf_bytes)
            except Exception as e:
                print(f"  ❌ Azure failed: {e}")
        
        # Fallback: Tesseract المحلي
        try:
            print("  → Trying Tesseract OCR...")
            return self.extract_with_tesseract(pdf_bytes)
        except Exception as e:
            print(f"  ❌ Tesseract failed: {e}")
            raise Exception("All OCR methods failed")
    
    # ===== Helper Methods =====
    
    def _get_text(self, document_text: str, text_anchor) -> str:
        """استخراج نص من text_anchor"""
        if not text_anchor.text_segments:
            return ""
        
        segments = []
        for segment in text_anchor.text_segments:
            start = int(segment.start_index)
            end = int(segment.end_index)
            segments.append(document_text[start:end])
        
        return "".join(segments)
    
    def _extract_google_table(self, document_text: str, table) -> List[List[str]]:
        """استخراج جدول من Google Doc AI"""
        rows = []
        for row in table.body_rows:
            row_data = []
            for cell in row.cells:
                cell_text = self._get_text(document_text, cell.layout.text_anchor)
                row_data.append(cell_text.strip())
            rows.append(row_data)
        return rows
    
    def _extract_azure_table(self, table) -> List[List[str]]:
        """استخراج جدول من Azure"""
        rows_dict = {}
        for cell in table.cells:
            row_idx = cell.row_index
            col_idx = cell.column_index
            
            if row_idx not in rows_dict:
                rows_dict[row_idx] = {}
            rows_dict[row_idx][col_idx] = cell.content
        
        # تحويل إلى List[List]
        rows = []
        for row_idx in sorted(rows_dict.keys()):
            row = []
            for col_idx in sorted(rows_dict[row_idx].keys()):
                row.append(rows_dict[row_idx][col_idx])
            rows.append(row)
        
        return rows
    
    def _table_to_markdown(self, table: List[List[str]]) -> str:
        """تحويل جدول إلى Markdown"""
        if not table:
            return ""
        
        lines = []
        
        # الصف الأول (الرأس)
        if table:
            header = " | ".join(table[0])
            lines.append(f"| {header} |")
            lines.append("|" + " --- |" * len(table[0]))
        
        # باقي الصفوف
        for row in table[1:]:
            row_text = " | ".join(row)
            lines.append(f"| {row_text} |")
        
        return "\n".join(lines)
    
    def _detect_sections(self, text: str) -> List[str]:
        """محاولة استخراج العناوين من النص"""
        lines = text.split("\n")
        sections = []
        
        for line in lines:
            line = line.strip()
            # عناوين محتملة: قصيرة، تنتهي بـ : أو رقم
            if len(line) < 100 and len(line) > 5:
                if line.endswith(":") or re.match(r"^\d+[\.\-]", line):
                    sections.append(line)
        
        return sections
    
    def _clean_arabic_text(self, text: str) -> str:
        """تنظيف النص العربي من مشاكل الترميز"""
        # إزالة مسافات زائدة
        text = re.sub(r'\s+', ' ', text)
        # إزالة أحرف غريبة
        text = re.sub(r'[^\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF\s\w\d\.,،؛:!؟\(\)\[\]\-]', '', text)
        return text.strip()

