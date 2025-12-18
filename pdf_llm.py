"""
LLM Integration Module
توليد الإجابات باستخدام OpenAI
"""
from typing import List, Dict, Tuple
import openai

from pdf_config import settings


# ===== Prompt Templates =====

SYSTEM_PROMPT = """أنت مساعد ذكي متخصص في قراءة وفهم الوثائق. مهمتك الإجابة على أسئلة المستخدم بناءً على المحتوى المقدم فقط.

قواعد الإجابة:
1. اقرأ المقاطع المرفقة بعناية وأجب على السؤال بوضوح
2. أعط إجابة مباشرة وواضحة بالعربية الفصيحة البسيطة
3. اذكر رقم الصفحة عند الإمكان (مثال: "حسب صفحة 4...")
4. إذا لم تجد الإجابة في المقاطع، قل: "المعلومة غير متوفرة في المستند"
5. لا تخمن أو تضيف معلومات من خارج المستند"""


def build_user_prompt(question: str, context_chunks: List[Dict]) -> str:
    """بناء user prompt مع السياق"""
    
    # بناء السياق
    context_parts = []
    for i, chunk in enumerate(context_chunks, start=1):
        metadata = chunk.get('metadata', {})
        page = metadata.get('page', '؟')
        section = metadata.get('section_title', '')
        text = chunk.get('text', '')
        
        context_part = f"""### [مقطع {i}] - صفحة {page}"""
        if section:
            context_part += f" - {section}"
        context_part += f"\n{text}\n"
        
        context_parts.append(context_part)
    
    context_text = "\n".join(context_parts)
    
    # بناء الـ prompt النهائي
    prompt = f"""المحتوى من المستند:
{context_text}

---
السؤال: {question}

الإجابة (أجب بشكل مباشر وواضح مع ذكر رقم الصفحة):"""
    
    return prompt


class LLMGenerator:
    """توليد الإجابات من LLM"""
    
    def __init__(self):
        openai.api_key = settings.OPENAI_API_KEY
        self.model = settings.OPENAI_LLM_MODEL
        self.temperature = settings.OPENAI_TEMPERATURE
        self.max_tokens = settings.OPENAI_MAX_TOKENS
    
    def generate_answer(
        self,
        question: str,
        context_chunks: List[Dict]
    ) -> Tuple[str, List[Dict]]:
        """توليد إجابة من السياق"""
        
        if not context_chunks:
            return "المعلومة غير متوفرة في المستند المرفوع.", []
        
        # بناء الـ prompt
        user_prompt = build_user_prompt(question, context_chunks)
        
        try:
            # استدعاء OpenAI
            response = openai.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt}
                ],
                temperature=self.temperature,
                max_tokens=self.max_tokens
            )
            
            answer = response.choices[0].message.content.strip()
            
            # استخراج المراجع (citations)
            citations = self._extract_citations(context_chunks)
            
            return answer, citations
        
        except Exception as e:
            print(f"❌ LLM generation error: {e}")
            return f"حدث خطأ في توليد الإجابة: {str(e)}", []
    
    def _extract_citations(self, chunks: List[Dict]) -> List[Dict]:
        """استخراج المراجع من المقاطع المستخدمة"""
        citations = []
        
        for chunk in chunks:
            metadata = chunk.get('metadata', {})
            text = chunk.get('text', '')
            
            # مقتطف قصير (أول 150 حرف)
            snippet = text[:150] + "..." if len(text) > 150 else text
            
            citation = {
                "page": metadata.get('page', 0),
                "section_title": metadata.get('section_title', ''),
                "snippet": snippet,
                "is_table": metadata.get('is_table', False)
            }
            
            citations.append(citation)
        
        return citations


_llm_generator = None

def get_llm_generator() -> LLMGenerator:
    global _llm_generator
    if _llm_generator is None:
        _llm_generator = LLMGenerator()
    return _llm_generator

