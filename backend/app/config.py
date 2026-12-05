from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings, loaded from environment variables / .env."""

    app_name: str = "TS-Researcher API"
    app_version: str = "0.1.0"
    api_prefix: str = "/api"

    # Comma-separated list of allowed CORS origins.
    cors_origins: str = "http://localhost:5173,http://localhost,http://127.0.0.1:5173"

    # Reserved for later phases — not used by the base skeleton yet.
    mysql_dsn: str = "mysql+pymysql://tsr:tsrpass@mysql:3306/ts_researcher"
    milvus_host: str = "milvus"
    milvus_port: int = 19530

    # LLM — OpenCode Go channel (Anthropic-compatible Messages API).
    llm_base_url: str = "https://opencode.ai/inference/go/anthropic"
    llm_api_key: str = ""
    llm_model: str = "deepseek-v4.1-flash"
    llm_max_tokens: int = 2048
    llm_timeout: float = 120.0
    llm_plugin_header: str = "opencode-console/0.1.16"

    # Embedding — self-hosted BGE-M3 via TEI. Runs locally to avoid API billing.
    embedding_base_url: str = "http://tei-embed:80"
    embedding_model: str = "BAAI/bge-m3"
    embedding_dim: int = 1024
    embedding_batch_size: int = 4
    embedding_timeout: float = 60.0
    embedding_api_key: str = ""

    # File storage & RAG parameters.
    upload_dir: str = "/app/uploads"
    max_upload_mb: int = 50
    chunk_size: int = 1000
    chunk_overlap: int = 150
    rag_recall_k: int = 30
    rag_rerank_top_n: int = 5
    rag_rrf_k: int = 60
    milvus_collection: str = "papers"
    rerank_base_url: str = ""
    rerank_model: str = "BAAI/bge-reranker-v2-m3"

    # Dataset analysis (module 2).
    dataset_dir: str = "/app/uploads/datasets"
    max_dataset_mb: int = 200
    allowed_dataset_formats: str = "csv,xlsx,parquet,npz"
    analysis_max_rows: int = 200000

    # Paper-to-PPT (module 3 side feature).
    pptx_dir: str = "/app/uploads/pptx"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
