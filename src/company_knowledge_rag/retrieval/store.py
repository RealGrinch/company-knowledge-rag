from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import numpy as np

from company_knowledge_rag.models import Chunk


class ChunkStore:
    def __init__(self, storage_dir: Path) -> None:
        self.storage_dir = Path(storage_dir)
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.storage_dir / "index.sqlite"
        self._ensure()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        return connection

    def _ensure(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS chunks (
                    id TEXT PRIMARY KEY,
                    payload TEXT NOT NULL,
                    embedding BLOB NOT NULL
                )
                """
            )

    def replace(self, chunks: list[Chunk], vectors: np.ndarray, embedder_name: str) -> None:
        if len(chunks) != len(vectors):
            raise ValueError("Число чанков и векторов не совпадает")
        with self._connect() as connection:
            connection.execute("DELETE FROM chunks")
            connection.execute("DELETE FROM meta")
            connection.executemany(
                "INSERT INTO chunks (id, payload, embedding) VALUES (?, ?, ?)",
                [
                    (chunk.id, json.dumps(chunk.to_dict(), ensure_ascii=False), vectors[i].astype(np.float32).tobytes())
                    for i, chunk in enumerate(chunks)
                ],
            )
            connection.execute(
                "INSERT INTO meta (key, value) VALUES (?, ?)",
                ("embedder", embedder_name),
            )
            connection.execute(
                "INSERT INTO meta (key, value) VALUES (?, ?)",
                ("dim", str(int(vectors.shape[1]) if len(vectors) else 0)),
            )

    def chunks(self) -> list[Chunk]:
        with self._connect() as connection:
            rows = connection.execute("SELECT payload FROM chunks").fetchall()
        items = [Chunk.from_dict(json.loads(row["payload"])) for row in rows]
        items.sort(key=lambda chunk: chunk.index)
        return items

    def vectors(self) -> np.ndarray:
        with self._connect() as connection:
            rows = connection.execute("SELECT payload, embedding FROM chunks").fetchall()
        if not rows:
            return np.zeros((0, 0), dtype=np.float32)
        paired = []
        for row in rows:
            chunk = Chunk.from_dict(json.loads(row["payload"]))
            vector = np.frombuffer(row["embedding"], dtype=np.float32)
            paired.append((chunk.index, vector))
        paired.sort(key=lambda item: item[0])
        return np.vstack([item[1] for item in paired])

    def embedder_name(self) -> str | None:
        with self._connect() as connection:
            row = connection.execute("SELECT value FROM meta WHERE key = 'embedder'").fetchone()
        return None if row is None else str(row["value"])

    def is_ready(self) -> bool:
        with self._connect() as connection:
            row = connection.execute("SELECT COUNT(*) AS n FROM chunks").fetchone()
        return bool(row and row["n"])
