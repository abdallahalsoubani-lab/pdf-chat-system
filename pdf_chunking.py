"""
Chunking & Metadata Module
تقسيم النص إلى مقاطع مع metadata
"""
import uuid
from typing import List, Dict
from pdf_config import settings
from pdf_ocr import PDFDocument


class Chunk:
    """مقطع نصي مع metadata"""
    def __init__(
        self,
        doc_id: str,
        chunk_id: str,
        text: str,
        page: int,
        section_title: str = "",
        chunk_index: int = 0,
        is_table: bool = False
    ):
        self.doc_id = doc_id
        self.chunk_id = chunk_id
        self.text = text
        self.page = page
        self.section_title = section_title
        self.chunk_index = chunk_index
        self.is_table = is_table
    
    def to_dict(self) -> Dict:
        return {
            "doc_id": self.doc_id,
            "chunk_id": self.chunk_id,
            "text": self.text,
            "page": self.page,
            "section_title": self.section_title,
            "chunk_index": self.chunk_index,
            "is_table": self.is_table
        }


class TextChunker:
    """تقسيم النص إلى مقاطع ذكية"""
    
    def __init__(
        self,
        chunk_size: int = None,
        chunk_overlap: int = None,
        table_max_size: int = None
    ):
        self.chunk_size = chunk_size or settings.CHUNK_SIZE
        self.chunk_overlap = chunk_overlap or settings.CHUNK_OVERLAP
        self.table_max_size = table_max_size or settings.TABLE_MAX_SIZE
    
    def chunk_document(self, doc: PDFDocument, doc_id: str = None) -> List[Chunk]:
        """
        تقسيم المستند الكامل إلى مقاطع
        """
        if not doc_id:
            doc_id = str(uuid.uuid4())
        
        chunks = []
        chunk_index = 0
        
        for page_data in doc.pages:
            page_num = page_data["page_num"]
            
            # 1. معالجة الجداول أولاً (كمقاطع منفصلة)
            for table in page_data["tables"]:
                table_text = table["content"]
                
                # تقسيم الجدول إن كان كبيراً جداً
                if len(table_text) > self.table_max_size:
                    table_chunks = self._split_long_table(table_text, self.table_max_size)
                    for i, chunk_text in enumerate(table_chunks):
                        chunk = Chunk(
                            doc_id=doc_id,
                            chunk_id=f"{doc_id}_c{chunk_index}",
                            text=chunk_text,
                            page=page_num,
                            section_title=f"جدول - صفحة {page_num}",
                            chunk_index=chunk_index,
                            is_table=True
                        )
                        chunks.append(chunk)
                        chunk_index += 1
                else:
                    chunk = Chunk(
                        doc_id=doc_id,
                        chunk_id=f"{doc_id}_c{chunk_index}",
                        text=table_text,
                        page=page_num,
                        section_title=f"جدول - صفحة {page_num}",
                        chunk_index=chunk_index,
                        is_table=True
                    )
                    chunks.append(chunk)
                    chunk_index += 1
            
            # 2. معالجة النص العادي
            page_text = page_data["text"]
            sections = page_data["sections"]
            
            # تحديد العنوان الحالي (أول عنوان في الصفحة أو "بدون عنوان")
            current_section = sections[0] if sections else f"صفحة {page_num}"
            
            # تقسيم النص
            text_chunks = self._split_text_with_overlap(page_text)
            
            for chunk_text in text_chunks:
                if len(chunk_text.strip()) < 50:  # تجاهل المقاطع القصيرة جداً
                    continue
                
                chunk = Chunk(
                    doc_id=doc_id,
                    chunk_id=f"{doc_id}_c{chunk_index}",
                    text=chunk_text,
                    page=page_num,
                    section_title=current_section,
                    chunk_index=chunk_index,
                    is_table=False
                )
                chunks.append(chunk)
                chunk_index += 1
        
        return chunks
    
    def _split_text_with_overlap(self, text: str) -> List[str]:
        """
        تقسيم النص مع overlap
        يحاول الحفاظ على الفقرات والجمل
        """
        if len(text) <= self.chunk_size:
            return [text]
        
        chunks = []
        start = 0
        
        while start < len(text):
            end = start + self.chunk_size
            
            # إذا وصلنا نهاية النص
            if end >= len(text):
                chunks.append(text[start:].strip())
                break
            
            # محاولة القطع عند نهاية جملة
            chunk_text = text[start:end]
            
            # البحث عن نهاية جملة (. أو ؟ أو !)
            last_sentence_end = max(
                chunk_text.rfind('.'),
                chunk_text.rfind('؟'),
                chunk_text.rfind('!'),
                chunk_text.rfind('।'),
                chunk_text.rfind('\n\n')
            )
            
            if last_sentence_end > self.chunk_size * 0.6:  # على الأقل 60% من الحجم
                end = start + last_sentence_end + 1
            else:
                # القطع عند مسافة
                space_pos = chunk_text.rfind(' ')
                if space_pos > self.chunk_size * 0.6:
                    end = start + space_pos
            
            chunks.append(text[start:end].strip())
            
            # الانتقال للمقطع التالي مع overlap
            start = end - self.chunk_overlap
        
        return chunks
    
    def _split_long_table(self, table_text: str, max_size: int) -> List[str]:
        """تقسيم جدول كبير إلى أجزاء"""
        lines = table_text.split('\n')
        
        if len(lines) <= 3:  # جدول صغير جداً
            return [table_text]
        
        chunks = []
        current_chunk = []
        current_size = 0
        
        # الاحتفاظ بالرأس
        header = lines[:2]  # أول سطرين (رأس الجدول + separator)
        header_text = '\n'.join(header)
        header_size = len(header_text)
        
        for i, line in enumerate(lines[2:], start=2):
            line_size = len(line)
            
            if current_size + line_size + header_size > max_size and current_chunk:
                # حفظ المقطع الحالي
                chunk_text = header_text + '\n' + '\n'.join(current_chunk)
                chunks.append(chunk_text)
                current_chunk = []
                current_size = 0
            
            current_chunk.append(line)
            current_size += line_size
        
        # المقطع الأخير
        if current_chunk:
            chunk_text = header_text + '\n' + '\n'.join(current_chunk)
            chunks.append(chunk_text)
        
        return chunks


def create_chunks(doc: PDFDocument, doc_id: str = None) -> List[Chunk]:
    """Helper function لإنشاء chunks من document"""
    chunker = TextChunker()
    return chunker.chunk_document(doc, doc_id)

