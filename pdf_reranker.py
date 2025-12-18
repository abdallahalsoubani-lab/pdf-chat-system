"""
Re-ranking Module
إعادة ترتيب النتائج لتحسين الدقة
"""
from typing import List, Dict, Optional
import cohere

from pdf_config import settings


class Reranker:
    """Re-ranking باستخدام Cohere"""
    
    def __init__(self):
        self.cohere_client = None
        self.use_cohere = False
        
        # محاولة تهيئة Cohere
        if settings.COHERE_API_KEY:
            try:
                self.cohere_client = cohere.Client(settings.COHERE_API_KEY)
                self.use_cohere = True
                print("✅ Cohere Reranker initialized")
            except Exception as e:
                print(f"⚠️ Cohere initialization failed: {e}")
    
    def rerank(
        self,
        query: str,
        documents: List[Dict],
        top_k: Optional[int] = None
    ) -> List[Dict]:
        """إعادة ترتيب المستندات"""
        if not documents:
            return []
        
        if top_k is None:
            top_k = settings.RERANK_TOP
        
        if len(documents) <= top_k:
            for doc in documents:
                if 'relevance_score' not in doc:
                    doc['relevance_score'] = doc.get('score', 0.5)
            return documents
        
        # استخدام Cohere
        if self.use_cohere and self.cohere_client:
            return self._rerank_with_cohere(query, documents, top_k)
        
        # Fallback
        sorted_docs = sorted(documents, key=lambda x: x.get('score', 0), reverse=True)
        for doc in sorted_docs[:top_k]:
            doc['relevance_score'] = doc.get('score', 0.5)
        return sorted_docs[:top_k]
    
    def _rerank_with_cohere(self, query: str, documents: List[Dict], top_k: int) -> List[Dict]:
        """Re-rank باستخدام Cohere"""
        try:
            texts = [doc['text'] for doc in documents]
            response = self.cohere_client.rerank(
                model=settings.COHERE_MODEL,
                query=query,
                documents=texts,
                top_n=top_k,
                return_documents=False
            )
            
            reranked = []
            for result in response.results:
                original_doc = documents[result.index].copy()
                original_doc['relevance_score'] = result.relevance_score
                original_doc['rerank_index'] = result.index
                reranked.append(original_doc)
            
            print(f"✅ Reranked {len(documents)} → {len(reranked)}")
            return reranked
        except Exception as e:
            print(f"❌ Cohere rerank error: {e}")
            sorted_docs = sorted(documents, key=lambda x: x.get('score', 0), reverse=True)
            for doc in sorted_docs[:top_k]:
                doc['relevance_score'] = doc.get('score', 0.5)
            return sorted_docs[:top_k]


_reranker = None

def get_reranker() -> Reranker:
    global _reranker
    if _reranker is None:
        _reranker = Reranker()
    return _reranker

