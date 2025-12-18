"""
PDF Chat API - FastAPI Application
"""
import uuid
import io
import json
from datetime import datetime
from typing import Optional
from pathlib import Path

from fastapi import FastAPI, File, UploadFile, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from pdf_config import settings
from pdf_ocr import OCREngine
from pdf_chunking import create_chunks
from pdf_embeddings import get_embedding_manager
from pdf_reranker import get_reranker
from pdf_llm import get_llm_generator


class ChatRequest(BaseModel):
    doc_id: str
    question: str
    k: int = 12


class ChatResponse(BaseModel):
    answer: str
    citations: list
    used_chunks: int
    processing_time_ms: float


class IngestResponse(BaseModel):
    ok: bool
    doc_id: str
    chunks_count: int
    pages: int
    ocr_used: bool
    processing_time_ms: float


class DocumentMeta(BaseModel):
    doc_id: str
    title: str
    total_pages: int
    chunks_count: int
    created_at: str
    ocr_used: bool


app = FastAPI(
    title="PDF Chat API - Arabic RAG",
    description="نظام محادثة مع PDF بالعربي مع دقة عالية",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

ocr_engine = OCREngine()
embedding_manager = get_embedding_manager()
reranker = get_reranker()
llm_generator = get_llm_generator()

documents_meta = {}
METADATA_FILE = Path("./documents_meta.json")

if METADATA_FILE.exists():
    try:
        with open(METADATA_FILE, 'r', encoding='utf-8') as f:
            documents_meta = json.load(f)
        print(f"✅ Loaded {len(documents_meta)} document(s) metadata")
    except:
        pass


def save_metadata():
    try:
        with open(METADATA_FILE, 'w', encoding='utf-8') as f:
            json.dump(documents_meta, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"⚠️ Could not save metadata: {e}")


@app.get("/")
def root():
    stats = embedding_manager.get_collection_stats()
    return {
        "ok": True,
        "service": "PDF Chat API - Arabic RAG",
        "version": "1.0.0",
        "documents": len(documents_meta),
        "total_chunks": stats.get("total_chunks", 0),
        "models": {
            "embeddings": settings.OPENAI_EMBEDDING_MODEL,
            "llm": settings.OPENAI_LLM_MODEL,
            "reranker": settings.COHERE_MODEL if settings.COHERE_API_KEY else "none"
        }
    }


@app.get("/health")
def health():
    return {"status": "healthy", "timestamp": datetime.now().isoformat()}


@app.post("/ingest", response_model=IngestResponse)
async def ingest_pdf(
    file: UploadFile = File(...),
    ocr: bool = Query(True)
):
    """رفع ومعالجة ملف PDF"""
    import time
    start_time = time.time()
    
    if not file.filename.endswith('.pdf'):
        raise HTTPException(status_code=400, detail="يجب أن يكون الملف PDF")
    
    pdf_bytes = await file.read()
    file_size_mb = len(pdf_bytes) / (1024 * 1024)
    
    if file_size_mb > settings.MAX_UPLOAD_MB:
        raise HTTPException(
            status_code=400,
            detail=f"حجم الملف كبير جداً. الحد الأقصى: {settings.MAX_UPLOAD_MB} ميجا"
        )
    
    print(f"📤 Ingesting: {file.filename} ({file_size_mb:.1f} MB)")
    
    try:
        print("🔍 Step 1: OCR & Parsing...")
        doc = ocr_engine.process_pdf(pdf_bytes, force_ocr=ocr)
        
        print("✂️ Step 2: Chunking...")
        doc_id = str(uuid.uuid4())
        chunks = create_chunks(doc, doc_id)
        print(f"   → Created {len(chunks)} chunks")
        
        print("🔢 Step 3: Generating embeddings...")
        added_count = embedding_manager.add_chunks(chunks)
        
        documents_meta[doc_id] = {
            "doc_id": doc_id,
            "title": file.filename,
            "total_pages": doc.total_pages,
            "chunks_count": added_count,
            "created_at": datetime.now().isoformat(),
            "ocr_used": doc.ocr_used
        }
        save_metadata()
        
        processing_time = (time.time() - start_time) * 1000
        print(f"✅ Ingestion complete: {doc_id} in {processing_time:.0f}ms")
        
        return IngestResponse(
            ok=True,
            doc_id=doc_id,
            chunks_count=added_count,
            pages=doc.total_pages,
            ocr_used=doc.ocr_used,
            processing_time_ms=processing_time
        )
    
    except Exception as e:
        print(f"❌ Ingestion error: {e}")
        raise HTTPException(status_code=500, detail=f"خطأ في معالجة الملف: {str(e)}")


@app.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    """المحادثة مع المستند"""
    import time
    start_time = time.time()
    
    if request.doc_id not in documents_meta:
        raise HTTPException(status_code=404, detail="المستند غير موجود")
    
    print(f"💬 Chat: doc={request.doc_id[:8]}... q='{request.question[:50]}...'")
    
    try:
        print(f"🔍 Step 1: Retrieving top {request.k}...")
        retrieved = embedding_manager.search(
            query=request.question,
            top_k=request.k,
            doc_id=request.doc_id
        )
        
        print(f"   → Retrieved {len(retrieved)} chunks")
        
        if not retrieved:
            return ChatResponse(
                answer="لم أجد معلومات ذات صلة في المستند.",
                citations=[],
                used_chunks=0,
                processing_time_ms=(time.time() - start_time) * 1000
            )
        
        best_score = retrieved[0].get('score', 0)
        if best_score < settings.MIN_SCORE:
            return ChatResponse(
                answer="المعلومة غير متوفرة في المستند المرفوع.",
                citations=[],
                used_chunks=0,
                processing_time_ms=(time.time() - start_time) * 1000
            )
        
        print(f"🎯 Step 2: Re-ranking to top {settings.RERANK_TOP}...")
        reranked = reranker.rerank(
            query=request.question,
            documents=retrieved,
            top_k=settings.RERANK_TOP
        )
        
        print(f"   → Re-ranked to {len(reranked)} chunks")
        
        print("🤖 Step 3: Generating answer...")
        answer, citations = llm_generator.generate_answer(
            question=request.question,
            context_chunks=reranked
        )
        
        processing_time = (time.time() - start_time) * 1000
        print(f"✅ Chat complete in {processing_time:.0f}ms")
        
        return ChatResponse(
            answer=answer,
            citations=citations,
            used_chunks=len(reranked),
            processing_time_ms=processing_time
        )
    
    except Exception as e:
        print(f"❌ Chat error: {e}")
        raise HTTPException(status_code=500, detail=f"خطأ في المحادثة: {str(e)}")


@app.get("/docs/{doc_id}/meta", response_model=DocumentMeta)
def get_document_meta(doc_id: str):
    if doc_id not in documents_meta:
        raise HTTPException(status_code=404, detail="المستند غير موجود")
    return DocumentMeta(**documents_meta[doc_id])


@app.get("/docs")
def list_documents():
    return {
        "ok": True,
        "total": len(documents_meta),
        "documents": list(documents_meta.values())
    }


@app.delete("/docs/{doc_id}")
def delete_document(doc_id: str):
    if doc_id not in documents_meta:
        raise HTTPException(status_code=404, detail="المستند غير موجود")
    
    try:
        deleted_count = embedding_manager.delete_document(doc_id)
        del documents_meta[doc_id]
        save_metadata()
        
        return {
            "ok": True,
            "doc_id": doc_id,
            "deleted_chunks": deleted_count
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"خطأ في الحذف: {str(e)}")


@app.post("/reset")
def reset_system(confirm: str = Query(...)):
    if confirm != "YES_DELETE_ALL":
        raise HTTPException(400, detail="أضف ?confirm=YES_DELETE_ALL للتأكيد")
    
    try:
        embedding_manager.reset_collection()
        documents_meta.clear()
        save_metadata()
        return {"ok": True, "message": "تم إعادة تعيين النظام"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    import uvicorn
    
    print("=" * 60)
    print("🚀 PDF Chat API - Arabic RAG")
    print("=" * 60)
    print(f"📚 Embeddings: {settings.OPENAI_EMBEDDING_MODEL}")
    print(f"🤖 LLM: {settings.OPENAI_LLM_MODEL}")
    print(f"🎯 Reranker: {settings.COHERE_MODEL if settings.COHERE_API_KEY else 'Disabled'}")
    print(f"💾 Vector Store: ChromaDB @ {settings.CHROMA_PERSIST_DIR}")
    print("=" * 60)
    
    uvicorn.run("pdf_api:app", host="0.0.0.0", port=8000, reload=True)

