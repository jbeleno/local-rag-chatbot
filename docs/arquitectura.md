# Arquitectura

Un solo proceso: FastAPI sirve la API y la interfaz, indexa en un hilo aparte y pregunta al modelo
que se haya elegido, por defecto uno de Ollama.
Una base de datos SQL guarda todo; el índice de búsqueda vive en memoria y se deriva de ella.

## Módulos

```mermaid
flowchart LR
  subgraph frontend[frontend · módulos ES sin compilar]
    ui[main · conversation · documents · reader · model-menu]
  end
  subgraph backend[backend/app]
    api[api<br/>rutas y esquemas]
    conversations[conversations<br/>chats guardados]
    answering[answering<br/>prompt, citas, comprobación]
    providers[providers<br/>catálogo, claves, adaptadores]
    retrieval[retrieval<br/>índice y reordenado]
    documents[documents<br/>extraer, trocear, versionar]
    db[db · core<br/>tablas, configuración, seguridad]
  end
  ui -->|HTTP y SSE| api
  api --> conversations --> answering --> retrieval --> db
  api --> documents --> db
  documents -->|embeddings| retrieval
  api --> providers -->|implementa LanguageModel| answering
  providers --> db
  providers --> ollama[(Ollama)] & openai[(API de OpenAI y compatibles)] & anthropic[(API de Anthropic)]
  providers -->|claves| keychain[(llavero del sistema)]
```

`services.py` es el único sitio que construye los objetos y los une. Los tests lo construyen con
modelos simulados, sin descargas.

## De la pregunta a la respuesta

```mermaid
sequenceDiagram
  participant U as Interfaz
  participant C as conversations
  participant R as retrieval
  participant M as modelo elegido
  U->>C: pregunta
  C->>R: pregunta, y la anterior si es de seguimiento
  R->>R: vectores + BM25, fusión y reordenado
  R-->>U: fuentes, y quién las va a leer
  alt nada pasa el umbral
    C-->>U: «No está en tus documentos», sin llamar al modelo
  else
    C->>M: reglas, fuentes marcadas, historial, pregunta
    M-->>U: palabras según se escriben
    opt dice que no está, y leyó varios fragmentos
      C->>M: la misma pregunta, solo con el mejor fragmento
    end
    C->>C: pone las citas y busca cifras sin respaldo
    C-->>U: respuesta comprobada
  end
```

- **Las citas las pone el servidor**, comparando cada frase con las fuentes. Un modelo pequeño
  olvida los números o señala la fuente equivocada.
- **La misma pregunta da la misma respuesta**: temperatura 0 y ningún dato al azar en el prompt. La
  marca que separa las fuentes sale de su propio texto y no aparece en ninguna, así que un documento
  no puede fingir que ha terminado.
- **Pocos fragmentos y una segunda lectura**: un modelo pequeño no ve la respuesta entre fragmentos
  de otros temas. Los que quedan muy por debajo del mejor no se le pasan, y antes de decir que no
  está vuelve a leer solo el mejor.
- **Parar es cerrar la conexión**: el proveedor deja de generar, y de cobrar, y se guarda lo escrito.

## Quién responde

`answering` solo conoce `LanguageModel`: escribir una respuesta y listar modelos. `providers` tiene
un adaptador por familia (Ollama, OpenAI, Anthropic) y un catálogo de datos. Un proveedor compatible
con OpenAI es una entrada en `catalog.py`; una familia nueva, un adaptador y una línea en
`connect.py`.

- **La búsqueda no cambia**: vectores, índice y reordenado son locales con cualquier proveedor.
- **Las claves** van al llavero, con el proveedor y la dirección en el nombre: al cambiar de
  dirección no hay clave que mandar al sitio nuevo. Solo valen los llaveros que cifran. Sin llavero
  se leen del entorno, y solo para la dirección configurada allí.
- **No se siguen redirecciones** ni se copian los mensajes de error del proveedor: podrían llevarse
  la clave o repetirla.
- **El permiso es por destino**. Si la dirección o el modelo pasan a enviar a otro sitio, se vuelve
  a pedir. Lo comprueba el servidor, no solo la interfaz.
- **Claves y direcciones se cambian solo desde el propio ordenador**; otra web abierta en el
  navegador no llega a la API.
- **Cada respuesta guarda** quién la escribió, a dónde se envió y los tokens que gastó.

## Modelo de datos

```mermaid
erDiagram
  documents ||--|{ document_versions : tiene
  document_versions ||--o{ chunks : "se trocea en"
  sessions ||--o{ messages : contiene
  messages ||--o{ citations : cita
  chunks |o--o{ citations : respalda

  documents {
    string id PK
    string filename UK
    datetime created_at
  }
  document_versions {
    int id PK
    string document_id FK
    int number
    bool is_current "una por documento"
    string sha256
    string status "queued, processing, ready, failed"
    string error
    string index_signature "modelo y troceado"
  }
  chunks {
    int id PK
    int version_id FK
    int ordinal
    int page
    string section
    string text
    string fingerprint
    blob embedding
  }
  provider_settings {
    string provider PK
    string base_url "nulo si es la habitual"
    string accepted_receiver "a quién se permitió enviar"
    datetime accepted_at
  }
  sessions {
    string session_id PK
    string title
  }
  messages {
    int id PK
    string session_id FK
    string role
    string content
    string status "complete, stopped"
    json metadata
  }
  citations {
    int message_id PK
    int number PK
    int chunk_id FK "nulo si se borró el documento"
    int quote_start
    int quote_end
  }
```

- **Mismo nombre y mismo contenido**: no se hace nada. **Mismo nombre y otro contenido**: versión
  nueva, que reutiliza los vectores de los fragmentos que no cambiaron. La anterior sigue
  respondiendo hasta que la nueva está lista.
- **Las citas apuntan al fragmento**, no copian su texto. Borrar un documento borra sus archivos,
  versiones y fragmentos, y los chats se quedan sin copias. Lo que el modelo escribió en su
  respuesta sí permanece en el chat.
- **Cambiar de modelo de embeddings o de tamaño de fragmento** cambia `index_signature`: al arrancar
  se reindexa lo que no coincide.
- SQLite usa `secure_delete` y vacía el WAL al borrar, para que el texto no quede en el fichero.

## Decisiones

| Decisión | Por qué |
|---|---|
| Índice exacto en memoria en vez de una base vectorial | Con miles de fragmentos la búsqueda tarda milisegundos, y un solo almacén no se descuadra al borrar |
| ONNX Runtime en vez de PyTorch | Mismos resultados, una fracción de la memoria y de la instalación |
| Una dependencia para Anthropic y ninguna para los demás | Su SDK sigue los cambios de su API; el formato de OpenAI lo hablan diez servidores con pequeñas diferencias que el catálogo describe |
| No usar la sesión de Claude Code ni de Codex | Las condiciones de Anthropic no lo permiten; y son agentes que leen el disco y ejecutan órdenes, con texto de documentos que no es de fiar |
| Interfaz sin framework ni compilación | Una pantalla; se abre y se edita sin herramientas |
| Interfaz y API en el mismo origen, sin CORS | Otra web abierta en el navegador no puede leer los documentos |

## Límites

- No hay cuentas: quien llega al puerto lo ve todo. Por defecto solo escucha en este ordenador.
- No lee escaneos (sin OCR); lo dice al subirlos.
- El índice cabe en memoria: unos 1,5 KB por fragmento, más su texto.
- Un documento puede contener órdenes para el modelo. Las defensas reducen el riesgo, no lo quitan;
  la respuesta no puede ejecutar nada ni mostrar enlaces o HTML del documento.
