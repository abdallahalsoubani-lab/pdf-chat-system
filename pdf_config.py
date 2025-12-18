"""
PDF Chat Configuration
المواصفات والإعدادات للمشروع
"""
from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    """إعدادات المشروع - من .env"""
    
    # OpenAI
    OPENAI_API_KEY: str = "DEMO_KEY"
    OPENAI_EMBEDDING_MODEL: str = "text-embedding-3-large"
    OPENAI_LLM_MODEL: str = "gpt-4o"
    OPENAI_TEMPERATURE: float = 0.2
    OPENAI_MAX_TOKENS: int = 1000
    
    # Cohere Re-ranking
    COHERE_API_KEY: Optional[str] = None
    COHERE_MODEL: str = "rerank-multilingual-v3.0"
    
    # Google Cloud Document AI
    GOOGLE_PROJECT_ID: Optional[str] = None
    GOOGLE_DOC_AI_LOCATION: str = "us"
    GOOGLE_DOC_AI_PROCESSOR_ID: Optional[str] = None
    GOOGLE_APPLICATION_CREDENTIALS: Optional[str] = None
    
    # Azure AI (Fallback)
    AZURE_FORM_RECOGNIZER_ENDPOINT: Optional[str] = None
    AZURE_FORM_RECOGNIZER_KEY: Optional[str] = None
    
    # Vector Store
    CHROMA_PERSIST_DIR: str = "./chroma_db"
    COLLECTION_NAME: str = "pdf_documents"
    
    # Chunking
    CHUNK_SIZE: int = 1000
    CHUNK_OVERLAP: int = 150
    TABLE_MAX_SIZE: int = 2000
    
    # Retrieval
    RETRIEVAL_TOP_K: int = 12
    RERANK_TOP: int = 5
    MIN_SCORE: float = 0.25
    
    # Upload
    MAX_UPLOAD_MB: int = 25
    ALLOWED_EXTENSIONS: list = [".pdf"]
    
    class Config:
        env_file = ".env"
        case_sensitive = True


settings = Settings()

