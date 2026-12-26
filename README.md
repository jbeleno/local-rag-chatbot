# Local RAG Chatbot

Pregunta a tus propios documentos (PDF, Word, Markdown y texto). Cada respuesta enlaza con la frase del documento de donde sale, y cuando el dato no está, lo dice. Por defecto responde un modelo local en **Ollama**, sin cuentas ni APIs de pago, y nada sale de tu ordenador. Si prefieres otro modelo, [eliges quién responde](#quién-responde) con tu propia clave.

## Qué hace

- **Citas que se abren en su sitio**: el número de la respuesta abre el documento en la frase citada, con su página si es un PDF.
- **«No está en tus documentos»**: si nada se parece a la pregunta, responde sin llamar al modelo. También avisa de las cifras de la respuesta que no aparecen en ninguna fuente.
- **Respuesta palabra a palabra**, que se puede parar; lo escrito se guarda.
- **Eliges quién responde**: Ollama, un servidor local o una API con tu clave. La caja dice siempre a quién se envía lo que preguntas.
- **Búsqueda híbrida**, siempre en tu ordenador: vectores multilingües (español, inglés y mezcla de ambos), BM25 para códigos y nombres exactos, y reordenado con un cross-encoder.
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

## Quién responde

Debajo de la caja está el modelo que responde. Al tocarlo salen los que tienes en Ollama y los que ya has usado; en «Proveedores y claves» se añaden los demás.

| Proveedor | Dirección | Modelo de partida | Clave |
|---|---|---|---|
| Ollama | `OLLAMA_BASE_URL` | `LLM_MODEL` | no |
| llama.cpp | `http://localhost:9931/v1` | el que tenga abierto | si el servidor la pide |
| LM Studio | `http://localhost:1234/v1` | el que tenga abierto | si el servidor la pide |
| vLLM | `http://localhost:8000/v1` | el que tenga abierto | si el servidor la pide |
| DeepSeek | `https://api.deepseek.com` | `deepseek-flash` | [tuya](https://platform.deepseek.com/api_keys) |
| OpenAI | `https://api.openai.com/v1` | `gpt-6-luna` | [tuya](https://platform.openai.com/api-keys) |
| Anthropic | `https://api.anthropic.com` | `claude-opus-5-6` | [tuya](https://platform.claude.com/settings/keys) |
| OpenRouter | `https://openrouter.ai/api/v1` | `deepseek/deepseek-v4.1-flash` | [tuya](https://openrouter.ai/settings/keys) |
| Groq | `https://api.groq.com/openai/v1` | `openai/gpt-oss-120b` | [tuya](https://console.groq.com/keys) |
| Mistral | `https://api.mistral.ai/v1` | `mistral-small-latest` | [tuya](https://console.mistral.ai/api-keys) |
| Otro compatible con OpenAI | la que escribas | el que escribas | si la pide |

La lista de modelos se pide al proveedor, así que puedes elegir cualquiera de los suyos.

- **Qué sale**: con un proveedor de fuera, tu pregunta, los fragmentos que hacen falta para responderla y los últimos mensajes del chat. Los archivos y la búsqueda se quedan aquí. La primera vez se pide permiso, y debajo de cada respuesta queda quién la escribió. OpenRouter lo pasa además a la empresa que ejecuta el modelo.
- **Dónde está la clave**: en el llavero del sistema (macOS, Windows, o Secret Service y KWallet en Linux). No se guarda en la base de datos ni vuelve al navegador, que solo ve sus cuatro últimos caracteres. Las claves y direcciones se cambian desde el propio ordenador, no desde otro de la red.
- **Sin llavero** (Docker, un servidor): `PROVIDER_KEYS__DEEPSEEK=…` en el entorno, con el nombre del proveedor en mayúsculas (`OPENAI`, `ANTHROPIC`, `OPENROUTER`, `GROQ`, `MISTRAL`, `CUSTOM`). La dirección propia, en `PROVIDER_URLS__CUSTOM`.
- **Coste**: se muestran los tokens que devuelve el proveedor. En dinero no se calcula nada; OpenRouter dice los créditos de cada respuesta.
- **Claude Code y Codex**: no se usan con tu sesión. Anthropic [no permite](https://code.claude.com/docs/en/legal-and-compliance) que otra aplicación pase peticiones por una suscripción, y OpenAI pide para esto [otro registro](https://developers.openai.com/siwc/token-sharing-open-source). Con una clave de API sí puedes usar sus modelos.

Para probar una clave antes de guardarla, sin que quede en el historial de la terminal:

```bash
cd backend
uv run python -m app.providers.check deepseek      # la pide sin mostrarla
uv run python -m app.providers.check custom --address https://mi-servidor/v1 --model mi-modelo
```

## Más sobre el uso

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

La interfaz avisa si Ollama no está abierto o falta el modelo, con el comando que lo arregla, y explica los fallos de los demás proveedores: clave, saldo, límite, modelo o red.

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
| Está entre los que lee el modelo | 37 de 38 |
| La respuesta da el dato (`qwen2.5:1.5b`) | 33 de 38 |
| Cita el fragmento correcto | 30 de 38 |
| Dice que no está cuando no está | 10 de 12 |
| Dice que no está y sí estaba | 0 de 38 |

Una cifra solo cuenta si está entera: 15 no vale por 5. Con `qwen2.5:7b` y con los proveedores de fuera no está medido. Los documentos son cortos y limpios: con los tuyos puede acertar menos. Un documento con órdenes ocultas para el modelo consiguió que las siguiera en 1 de los 24 intentos de `evals/injections.json`.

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
| GET | `/api/providers` | Proveedores: dirección, modelo, si hay clave y a quién envían |
| GET | `/api/providers/{id}/models` | Los modelos que ofrece |
| POST | `/api/providers/{id}/test` | Comprobar que responde |
| PUT / DELETE | `/api/providers/{id}/key` | Guardar o borrar la clave (no se puede leer) |
| PUT | `/api/providers/{id}/address` | Cambiar la dirección de un servidor propio |
| PUT / DELETE | `/api/providers/{id}/consent` | Permitir o dejar de permitir que se le envíen preguntas |
| GET | `/health` | Estado del servidor y de Ollama |

Las preguntas aceptan `provider` y `model`; sin ellos responde el modelo de `.env`. Los errores llevan `error`, un código fijo, y `detail`, una explicación.

## Desarrollo

La estructura, el modelo de datos y las decisiones están en [`docs/arquitectura.md`](docs/arquitectura.md).

```bash
cd backend
uv run ruff check . && uv run ruff format --check . && uv run mypy
uv run pytest                                   # sin Ollama ni descargas
node --test ../frontend/tests/*.test.js         # Node 22 o superior
```

Antes de publicar, todo de una vez, desde la raíz del repo: estilo, tipos, tests con SQLite y PostgreSQL, interfaz, navegador y calidad de la búsqueda.

```bash
./check.sh
```

Necesita PostgreSQL instalado: arranca uno temporal que no abre ningún puerto. Para usar otro, pon en `TEST_DATABASE_URL` una base **desechable** (los tests la vacían). La primera vez descarga Chromium y los modelos de búsqueda; con `BROWSER_CHANNEL=chrome` usa tu Chrome.

Añadir un proveedor compatible con OpenAI es una entrada en [`catalog.py`](backend/app/providers/catalog.py).

## Licencia

Proyecto personal de exploración. Disponible para uso educativo.
