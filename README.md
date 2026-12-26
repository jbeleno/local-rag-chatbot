# Local RAG Chatbot

[![CI](https://github.com/jbeleno/local-rag-chatbot/actions/workflows/ci.yml/badge.svg)](https://github.com/jbeleno/local-rag-chatbot/actions/workflows/ci.yml)

Chatbot **RAG** que responde preguntas sobre tus propios documentos (PDF, TXT, DOCX) con un LLM local en **Ollama**, embeddings de **Sentence-Transformers** y **ChromaDB**. Sin APIs de pago: solo el modo híbrido, opcional, envía tu pregunta a un buscador web.

## Qué hace

- **Dos modos**: solo documentos, o híbrido (documentos + búsqueda web con `ddgs`, un metabuscador que consulta DuckDuckGo y otros).
- **Reranking con cross-encoder** de los fragmentos recuperados (modo documentos).
- **Expansión de consultas** con un diccionario corto de sinónimos en español, de 11 entradas (modo documentos).
- **Caché en dos capas**: LRU para los embeddings de las consultas y TTL para las respuestas a un prompt idéntico.
- **5 estrategias de chunking**: `recursive`, `paragraphs`, `characters`, `tokens` (aproximados) y `adaptive`, que elige según el tipo de archivo.
- **Memoria conversacional** por sesión en SQLite o PostgreSQL.
- **Ingesta en segundo plano**.
- Interfaz en español e inglés; la respuesta sigue el idioma de la pregunta.

## Instalación

### Requisitos

- [uv](https://docs.astral.sh/uv/) 0.11 o superior (instala Python 3.13 si no lo tienes).
- [Ollama](https://ollama.com/download).
- Linux, Windows o macOS 14+ con Apple Silicon (PyTorch ya no publica paquetes para Mac Intel).
- Con `qwen2.5:7b`: 16 GB de RAM recomendados y unos 5 GB de disco para el modelo. Con menos RAM, usa un modelo pequeño.
- Internet la primera vez: dependencias, el modelo de Ollama y los dos modelos de Hugging Face (embeddings y reranker).

### 1. Clonar

```bash
git clone https://github.com/jbeleno/local-rag-chatbot.git
cd local-rag-chatbot
```

### 2. Descargar el modelo

```bash
ollama pull qwen2.5:7b
```

Si Ollama no está ya corriendo, déjalo en otra terminal con `ollama serve`.

### 3. Configurar (opcional)

```bash
cp .env.example .env
```

Los valores por defecto funcionan. Para otro modelo, cambia `LLM_MODEL` (por ejemplo `qwen2.5:0.5b`, ~400 MB, sirve para probar pero responde peor).

### 4. Arrancar el backend

```bash
cd backend
uv sync
uv run uvicorn app.main:app
```

API en <http://localhost:8000>, documentación interactiva en <http://localhost:8000/docs>.

### 5. Arrancar el frontend

En otra terminal, desde la raíz del repo:

```bash
python3 -m http.server 3000 --directory frontend
```

Abre <http://localhost:3000>.

### 6. Comprobar que funciona

Sube un documento (PDF, TXT o DOCX) desde la interfaz y pregunta por algo que contenga. O, desde la raíz del repo:

```bash
curl http://localhost:8000/health
printf 'El código de la puerta del laboratorio es 4815.\n' > prueba.txt
curl -F "file=@prueba.txt" http://localhost:8000/api/documents/upload
curl http://localhost:8000/api/documents/list
curl -H "Content-Type: application/json" \
  -d '{"query": "¿Cuál es el código de la puerta del laboratorio?"}' \
  http://localhost:8000/api/chat/query-docs
rm prueba.txt
```

La subida responde `processing`; el documento aparece en la lista cuando termina (la primera vez tarda más porque descarga los modelos). La respuesta trae `answer`, `sources` (ids de documento) y `relevant_chunks`.

`/health` solo confirma que la API está arriba; no comprueba Ollama.

### Problemas típicos

| Síntoma | Causa y arreglo |
|---|---|
| La pregunta devuelve 500 con `Failed to connect to Ollama` | Ollama no está corriendo (`ollama serve`) o `OLLAMA_BASE_URL` apunta a otro sitio. |
| 500 con `model ... not found` | Falta `ollama pull <LLM_MODEL>`. |
| El puerto 8000 o 3000 está ocupado | Usa `--port` en uvicorn u otro puerto en `http.server`. Si cambias el del backend, actualiza las dos URLs `localhost:8000` de `frontend/script.js`. |
| El documento subido no aparece | El procesamiento falló (por ejemplo, un PDF escaneado sin texto): mira el log del backend. |
| Responde "no tengo esa información" a algo que sí está | El modelo de embeddings por defecto está entrenado en inglés. Para documentos en español prueba `EMBEDDING_MODEL=paraphrase-multilingual-MiniLM-L12-v2` y vuelve a subirlos en una colección nueva (borra `data/chroma_db`). |

## Arquitectura

```
                 ┌──────────────────┐
                 │  Frontend (HTML) │
                 │  i18n EN/ES      │
                 └────────┬─────────┘
                          │ HTTP
                          ▼
┌──────────────────────────────────────────────────┐
│                  FastAPI                         │
│  /api/documents/upload   /api/chat/query         │
└────────┬───────────────────────────┬─────────────┘
         │                           │
         ▼                           ▼
┌──────────────────┐         ┌────────────────────┐
│ DocumentProcessor│         │   ChatService      │
│ - extract text   │         │ - mode selection   │
│ - chunk          │         │ - memory load      │
│   (5 strategies) │         └────────┬───────────┘
└────────┬─────────┘                  │
         ▼                            ▼
┌──────────────────┐         ┌────────────────────┐
│   Embeddings     │◀────────│  QueryExpansion    │
│   (sbert local)  │         │  (synonyms)        │
└────────┬─────────┘         └────────┬───────────┘
         ▼                            ▼
┌──────────────────┐         ┌────────────────────┐
│   ChromaDB       │────────▶│   Reranker         │
│   (persistent)   │         │  (cross-encoder)   │
└──────────────────┘         └────────┬───────────┘
                                      │
                                      ▼
                             ┌────────────────────┐
                             │  Ollama LLM        │
                             │  (local inference) │
                             └────────┬───────────┘
                                      │
                                      ▼
                             ┌────────────────────┐
                             │  Memory store      │
                             │  PG or SQLite      │
                             └────────────────────┘
```

### Cómo responde una pregunta (modo documentos)

1. Expande la pregunta con sinónimos.
2. Calcula el embedding (o lo toma de la caché).
3. Recupera de ChromaDB `2 × TOP_K_RESULTS` candidatos.
4. El cross-encoder los reordena y se queda con `RERANKING_TOP_K`.
5. Arma el prompt con el contexto y, en `/api/chat/message`, el historial de la sesión.
6. Genera con Ollama (o devuelve la respuesta cacheada de ese mismo prompt).

El modo híbrido no expande ni reordena: recupera `TOP_K_RESULTS` fragmentos, descarta los que superan `RELEVANCE_THRESHOLD` y, si la pregunta parece necesitar datos actuales, añade resultados web.

## API

| Método | Ruta | Para qué |
|---|---|---|
| POST | `/api/documents/upload` | Subir PDF, TXT o DOCX (`.doc` se rechaza) |
| GET | `/api/documents/list` | Listar documentos |
| DELETE | `/api/documents/{document_id}` | Borrar un documento y sus fragmentos |
| POST | `/api/chat/message` | Preguntar con memoria de sesión (`mode`: `docs` o `hybrid`) |
| POST | `/api/chat/query`, `/api/chat/query-docs` | Preguntar a los documentos, sin memoria |
| POST | `/api/chat/query-hybrid` | Documentos + web, sin memoria |
| GET / DELETE | `/api/chat/history/{session_id}` | Ver o borrar el historial |
| GET | `/api/chat/sessions` | Listar sesiones |
| DELETE | `/api/chat/sessions/cleanup-empty` | Borrar sesiones vacías |
| GET | `/health` | Estado de la API |

## Configuración

Variables de entorno o `.env` en la raíz; la lista está en [`.env.example`](.env.example) y los valores por defecto en `backend/app/core/config.py`.

- `TOP_K_RESULTS` (4) y `RERANKING_TOP_K` (5): cuántos fragmentos se recuperan y cuántos sobreviven al reranking.
- `RELEVANCE_THRESHOLD` (0.8): distancia máxima de ChromaDB (L2 al cuadrado) en modo híbrido; más bajo es más estricto.
- `DATABASE_URL`: si empieza por `postgresql`, la memoria va a PostgreSQL. Las tablas se crean al arrancar.

Los datos (vectores, documentos subidos, SQLite) quedan en `data/`.

## Tests

No necesitan Ollama ni descargan modelos: usan un LLM, embeddings, reranker y buscador simulados.

```bash
cd backend
uv run ruff check .
uv run pytest
```

Para probar la memoria contra PostgreSQL, apunta a una base **desechable** (los tests borran sus tablas):

```bash
TEST_DATABASE_URL=postgresql://usuario@localhost:5432/rag_test uv run pytest --no-cov
```

## Estructura

```
backend/
  app/
    api/         rutas de documentos y chat
    core/        configuración, base de datos, dependencias, validación
    models/      esquemas Pydantic y modelos SQLAlchemy
    services/    RAG, chunking, reranking, expansión, caché, memoria, búsqueda web
  alembic/       migraciones
  tests/
frontend/        HTML, CSS y JS sin build
.env.example
```

Stack: FastAPI, Ollama, ChromaDB, Sentence-Transformers, SQLAlchemy y `langchain-text-splitters` para el chunking.

## Pendiente

Streaming de respuestas, búsqueda híbrida BM25 + vectores, evaluación automática del RAG y Docker.

## Licencia

Proyecto personal de exploración. Disponible para uso educativo.
