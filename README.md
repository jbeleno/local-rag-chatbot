# Local RAG Chatbot

[![CI](https://github.com/jbeleno/local-rag-chatbot/actions/workflows/ci.yml/badge.svg)](https://github.com/jbeleno/local-rag-chatbot/actions/workflows/ci.yml)

Pregunta a tus propios documentos (PDF, Word, Markdown y texto) con un modelo local en **Ollama**. Cada respuesta enlaza con la frase del documento de donde sale, y cuando el dato no está, lo dice. Sin APIs de pago ni cuentas: solo el modo «Documentos y web», opcional, envía tu pregunta a un buscador.

## Qué hace

- **Citas que se abren en su sitio**: el número de la respuesta abre el documento en la frase citada, con su página si es un PDF.
- **«No está en tus documentos»**: si nada se parece a la pregunta, responde sin llamar al modelo. También avisa de las cifras de la respuesta que no aparecen en ninguna fuente.
- **Respuesta palabra a palabra**, que se puede parar; lo escrito se guarda.
- **Búsqueda híbrida**: vectores multilingües (español, inglés y mezcla de ambos), BM25 para códigos y nombres exactos, y reordenado con un cross-encoder.
- **Versiones**: subir otra vez un archivo con el mismo nombre crea una versión nueva y solo recalcula lo que cambió.
- **Borrar borra**: archivo, texto y vectores.
- Chats guardados en SQLite o PostgreSQL, interfaz en español e inglés, tema claro y oscuro, teclado y móvil.

## Instalación

### Requisitos

- [uv](https://docs.astral.sh/uv/) 0.11 o superior (instala Python 3.13 si no lo tienes).
- [Ollama](https://ollama.com/download).
- Con `qwen2.5:7b`: 16 GB de RAM recomendados y unos 5 GB de disco para el modelo. Con menos, usa uno pequeño.
- Internet la primera vez: dependencias, el modelo de Ollama y los dos modelos de búsqueda de Hugging Face (250 MB en ARM, como los Mac con Apple Silicon; 600 MB en x86).

### 1. Clonar y descargar el modelo

```bash
git clone https://github.com/jbeleno/local-rag-chatbot.git
cd local-rag-chatbot
ollama pull qwen2.5:7b
```

Si Ollama no está ya abierto, déjalo en otra terminal con `ollama serve`.

### 2. Arrancar

```bash
cd backend
uv sync
uv run uvicorn app.main:app
```

Abre <http://localhost:8000>, sube un documento y pregunta. La documentación de la API está en <http://localhost:8000/docs>.

### 3. Configurar (opcional)

Los valores por defecto funcionan. Para cambiarlos, `cp .env.example .env` en la raíz. Con poca memoria, `LLM_MODEL=qwen2.5:1.5b` (1 GB) es el más pequeño que responde bien; `qwen2.5:0.5b` solo sirve para ver que arranca.

### Probar sin interfaz

```bash
printf 'El código de la puerta del laboratorio es 4815.\n' > prueba.txt
curl -F "file=@prueba.txt" http://localhost:8000/api/documents/upload
curl http://localhost:8000/api/documents/list
curl -H "Content-Type: application/json" \
  -d '{"query": "¿Cuál es el código de la puerta del laboratorio?"}' \
  http://localhost:8000/api/chat/query-docs
rm prueba.txt
```

La subida responde `processing`; en la lista, `status` pasa a `ready` cuando se puede preguntar.

### Venir de la versión 1

`git pull`, `uv sync` y arrancar. Los chats se conservan y los documentos se vuelven a leer solos, con los modelos nuevos. Si había dos con el mismo nombre, quedan como versiones de uno. Cuando los veas todos en la lista, borra `data/chroma_db`: ya no se usa y guarda texto de tus documentos. Ya no hace falta arrancar el frontend aparte.

### Problemas típicos

La interfaz avisa si Ollama no está abierto o falta el modelo, con el comando que lo arregla.

| Síntoma | Causa y arreglo |
|---|---|
| El puerto 8000 está ocupado | `uv run uvicorn app.main:app --port 8010` |
| `403` al abrirlo desde otro dispositivo | Arranca con `--host 0.0.0.0` y añade el nombre o la IP a `ALLOWED_HOSTS`. No hay cuentas: quien llegue lo verá todo. |
| «No tiene texto. ¿Es un escaneo?» | El PDF son imágenes. Pásale antes un OCR. |
| Dice que no está algo que sí está | Mira «Lo más parecido que hay», debajo de la respuesta. Si el dato aparece ahí, el modelo es pequeño: prueba uno mayor. |

## Cuánto acierta

`evals/` tiene 12 documentos ficticios y 100 preguntas en español e inglés: literales, con otras palabras, por código, sin tildes, de seguimiento, con el documento en un idioma y la pregunta en otro, y 24 sin respuesta. La mitad sirve para ajustar y la otra mitad para comprobar.

| Con la mitad de comprobar | Resultado |
|---|---|
| El fragmento correcto sale el primero | 32 de 38 |
| Está entre los cinco que lee el modelo | 37 de 38 |
| La respuesta da el dato (`qwen2.5:1.5b`) | 34 de 38 |
| Cita el fragmento correcto | 31 de 38 |
| Dice que no está cuando no está | 10 de 12 |
| Dice que no está y sí estaba | 1 de 38 |

Con `qwen2.5:7b` no está medido. Los documentos son cortos y limpios: con los tuyos puede acertar menos. Un documento con órdenes ocultas para el modelo consiguió que las siguiera en 1 de los 24 intentos de `evals/injections.json`.

```bash
uv run python -m evals search              # solo búsqueda, sin Ollama
uv run python -m evals answers             # respuestas, con tu LLM_MODEL
uv run python -m evals injections          # documentos con órdenes ocultas
```

## API

| Método | Ruta | Para qué |
|---|---|---|
| POST | `/api/documents/upload` | Subir PDF, DOCX, MD o TXT |
| GET | `/api/documents/list` | Documentos, con su estado y versión |
| GET | `/api/documents/{id}` | Un documento |
| GET | `/api/documents/{id}/text` | Su texto por fragmentos (`?version=`) |
| GET | `/api/documents/{id}/file` | El archivo original (`?version=`) |
| DELETE | `/api/documents/{id}` | Borrarlo con todas sus versiones |
| POST | `/api/chat/message` | Preguntar en una conversación (`mode`: `docs` o `hybrid`) |
| POST | `/api/chat/message/stream` | Lo mismo, según se escribe (SSE: `sources`, `token`, `done`, `error`) |
| POST | `/api/chat/query`, `/api/chat/query-docs` | Preguntar sin guardar |
| POST | `/api/chat/query-hybrid` | Documentos y web, sin guardar |
| GET / DELETE | `/api/chat/history/{session_id}` | Ver o borrar una conversación |
| GET | `/api/chat/sessions` | Conversaciones |
| GET | `/health` | Estado del servidor y de Ollama |

Los errores llevan `error`, un código fijo, y `detail`, una explicación.

## Desarrollo

La estructura, el modelo de datos y las decisiones están en [`docs/arquitectura.md`](docs/arquitectura.md).

```bash
cd backend
uv run ruff check . && uv run ruff format --check . && uv run mypy
uv run pytest                                   # sin Ollama ni descargas
node --test ../frontend/tests/*.test.js         # Node 22 o superior
```

Los tests de navegador necesitan Chromium:

```bash
uv run --group e2e playwright install chromium
uv run --group e2e pytest --no-cov tests/e2e
```

Para pasar la suite contra PostgreSQL, apunta a una base **desechable** (los tests la vacían):

```bash
TEST_DATABASE_URL=postgresql://usuario@localhost:5432/rag_test uv run pytest --no-cov
```

## Licencia

Proyecto personal de exploración. Disponible para uso educativo.
