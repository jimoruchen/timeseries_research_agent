"""Milvus storage for paper chunks (dense BGE-M3 vectors)."""

import logging

from pymilvus import (
    Collection,
    CollectionSchema,
    DataType,
    FieldSchema,
    connections,
    utility,
)

from app.config import settings

logger = logging.getLogger(__name__)

REQUIRED_SCALAR_FIELDS = {"models", "datasets"}


def _connect() -> None:
    connections.connect(alias="default", host=settings.milvus_host, port=str(settings.milvus_port))


class MilvusStore:
    def __init__(self) -> None:
        _connect()
        self.name = settings.milvus_collection
        self._ensure_collection()
        self.collection.load()

    def _ensure_collection(self) -> None:
        if utility.has_collection(self.name):
            self.collection = Collection(self.name)
            existing = {f.name for f in self.collection.schema.fields}
            if REQUIRED_SCALAR_FIELDS.issubset(existing):
                return
            logger.warning(
                "collection %s is missing fields %s; recreating",
                self.name,
                REQUIRED_SCALAR_FIELDS - existing,
            )
            utility.drop_collection(self.name)
        self._create_collection()

    def _create_collection(self) -> None:
        fields = [
            FieldSchema("pk", DataType.VARCHAR, is_primary=True, max_length=128),
            FieldSchema("paper_id", DataType.VARCHAR, max_length=64),
            FieldSchema("chunk_index", DataType.INT64),
            FieldSchema("section", DataType.VARCHAR, max_length=256),
            FieldSchema("page", DataType.INT64),
            FieldSchema("title", DataType.VARCHAR, max_length=512),
            FieldSchema("year", DataType.INT64),
            FieldSchema("venue", DataType.VARCHAR, max_length=255),
            FieldSchema("models", DataType.VARCHAR, max_length=512),
            FieldSchema("datasets", DataType.VARCHAR, max_length=512),
            FieldSchema("text", DataType.VARCHAR, max_length=65535),
            FieldSchema("embedding", DataType.FLOAT_VECTOR, dim=settings.embedding_dim),
        ]
        schema = CollectionSchema(fields, description="paper chunks (BGE-M3 dense)")
        self.collection = Collection(self.name, schema)
        self.collection.create_index(
            "embedding",
            {
                "index_type": "HNSW",
                "metric_type": "COSINE",
                "params": {"M": 16, "efConstruction": 200},
            },
        )
        logger.info("created milvus collection %s", self.name)

    def delete_paper(self, paper_id: str) -> None:
        self.collection.delete(f'paper_id == "{paper_id}"')
        self.collection.flush()

    def upsert_chunks(self, rows: list[dict]) -> None:
        if not rows:
            return
        field_names = [f.name for f in self.collection.schema.fields]
        columns = [[row.get(name) for row in rows] for name in field_names]
        self.collection.upsert(columns)
        self.collection.flush()

    def search(self, vector: list[float], top_k: int, expr: str | None = None) -> list[dict]:
        results = self.collection.search(
            data=[vector],
            anns_field="embedding",
            param={"metric_type": "COSINE", "params": {"ef": 64}},
            limit=top_k,
            expr=expr or None,
            output_fields=[
                "paper_id",
                "chunk_index",
                "section",
                "page",
                "title",
                "year",
                "venue",
                "models",
                "datasets",
                "text",
            ],
        )
        out: list[dict] = []
        for hits in results:
            for hit in hits:
                entity = hit.entity
                out.append(
                    {
                        "id": hit.id,
                        "score": float(hit.score),
                        "paper_id": entity.get("paper_id"),
                        "chunk_index": entity.get("chunk_index"),
                        "section": entity.get("section"),
                        "page": entity.get("page"),
                        "title": entity.get("title"),
                        "year": entity.get("year"),
                        "venue": entity.get("venue"),
                        "models": entity.get("models"),
                        "datasets": entity.get("datasets"),
                        "text": entity.get("text"),
                    }
                )
        return out


_store: MilvusStore | None = None


def get_milvus_store() -> MilvusStore:
    global _store
    if _store is None:
        _store = MilvusStore()
    return _store
