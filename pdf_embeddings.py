"""
Embeddings & Vector Store Module
توليد embeddings وتخزينها في ChromaDB
"""
import os
import numpy as np
from typing import List, Dict, Optional
import chromadb
from chromadb.config import Settings as ChromaSettings
from chromadb.utils import embedding_functions
import openai

from pdf_config import settings
from pdf_chunking import Chunk


class EmbeddingManager:
    """إدارة embeddings مع OpenAI + ChromaDB"""
    
    def __init__(self):
        # تهيئة OpenAI
        self.openai_key = settings.OPENAI_API_KEY
        openai.api_key = self.openai_key
        
        # تهيئة ChromaDB
        self.chroma_client = chromadb.PersistentClient(
            path=settings.CHROMA_PERSIST_DIR,
            settings=ChromaSettings(
                anonymized_telemetry=False,
                allow_reset=True
            )
        )
        
        # Embedding function
        self.embedding_function = embedding_functions.OpenAIEmbeddingFunction(
            api_key=self.openai_key,
            model_name=settings.OPENAI_EMBEDDING_MODEL
        )
        
        # الحصول على أو إنشاء collection
        try:
            self.collection = self.chroma_client.get_collection(
                name=settings.COLLECTION_NAME,
                embedding_function=self.embedding_function
            )
            print(f"✅ Loaded existing collection: {settings.COLLECTION_NAME}")
        except:
            self.collection = self.chroma_client.create_collection(
                name=settings.COLLECTION_NAME,
                embedding_function=self.embedding_function,
                metadata={"hnsw:space": "cosine"}  # استخدام cosine similarity
            )
            print(f"✅ Created new collection: {settings.COLLECTION_NAME}")
    
    def embed_text(self, text: str) -> List[float]:
        """توليد embedding لنص واحد"""
        try:
            response = openai.embeddings.create(
                model=settings.OPENAI_EMBEDDING_MODEL,
                input=text
            )
            embedding = response.data[0].embedding
            
            # L2 normalization
            embedding = self._normalize_l2(embedding)
            
            return embedding
        except Exception as e:
            print(f"❌ Embedding error: {e}")
            raise
    
    def add_chunks(self, chunks: List[Chunk]) -> int:
        """
        إضافة chunks إلى vector store
        Returns: عدد الـ chunks المضافة
        """
        if not chunks:
            return 0
        
        # تحضير البيانات
        ids = [chunk.chunk_id for chunk in chunks]
        documents = [chunk.text for chunk in chunks]
        metadatas = [
            {
                "doc_id": chunk.doc_id,
                "page": chunk.page,
                "section_title": chunk.section_title,
                "chunk_index": chunk.chunk_index,
                "is_table": chunk.is_table
            }
            for chunk in chunks
        ]
        
        # إضافة إلى ChromaDB (سيقوم بتوليد embeddings تلقائياً)
        try:
            self.collection.add(
                ids=ids,
                documents=documents,
                metadatas=metadatas
            )
            print(f"✅ Added {len(chunks)} chunks to vector store")
            return len(chunks)
        except Exception as e:
            print(f"❌ Error adding chunks: {e}")
            raise
    
    def search(
        self,
        query: str,
        top_k: int = None,
        doc_id: Optional[str] = None,
        filter_tables_only: bool = False
    ) -> List[Dict]:
        """البحث في vector store"""
        if top_k is None:
            top_k = settings.RETRIEVAL_TOP_K
        
        # بناء الفلاتر
        where = {}
        if doc_id:
            where["doc_id"] = doc_id
        if filter_tables_only:
            where["is_table"] = True
        
        where_filter = where if where else None
        
        try:
            results = self.collection.query(
                query_texts=[query],
                n_results=top_k,
                where=where_filter
            )
            
            # تنسيق النتائج
            formatted_results = []
            
            if results['ids'] and results['ids'][0]:
                for i, chunk_id in enumerate(results['ids'][0]):
                    formatted_results.append({
                        "chunk_id": chunk_id,
                        "text": results['documents'][0][i],
                        "metadata": results['metadatas'][0][i],
                        "distance": results['distances'][0][i] if 'distances' in results else 0,
                        "score": 1 - results['distances'][0][i]
                    })
            
            return formatted_results
        
        except Exception as e:
            print(f"❌ Search error: {e}")
            raise
    
    def delete_document(self, doc_id: str) -> int:
        """حذف جميع chunks لمستند معين"""
        try:
            results = self.collection.get(where={"doc_id": doc_id})
            if results['ids']:
                self.collection.delete(ids=results['ids'])
                return len(results['ids'])
            return 0
        except Exception as e:
            print(f"❌ Error deleting document: {e}")
            return 0
    
    def get_collection_stats(self) -> Dict:
        """إحصائيات الـ collection"""
        try:
            count = self.collection.count()
            return {"total_chunks": count}
        except:
            return {"total_chunks": 0}
    
    def _normalize_l2(self, vector: List[float]) -> List[float]:
        """L2 normalization"""
        arr = np.array(vector)
        norm = np.linalg.norm(arr)
        if norm == 0:
            return vector
        return (arr / norm).tolist()
    
    def reset_collection(self):
        """إعادة تعيين الـ collection"""
        try:
            self.chroma_client.delete_collection(settings.COLLECTION_NAME)
            self.collection = self.chroma_client.create_collection(
                name=settings.COLLECTION_NAME,
                embedding_function=self.embedding_function,
                metadata={"hnsw:space": "cosine"}
            )
            print("✅ Collection reset")
        except Exception as e:
            print(f"❌ Reset error: {e}")


_embedding_manager = None

def get_embedding_manager() -> EmbeddingManager:
    """الحصول على instance واحد"""
    global _embedding_manager
    if _embedding_manager is None:
        _embedding_manager = EmbeddingManager()
    return _embedding_manager

