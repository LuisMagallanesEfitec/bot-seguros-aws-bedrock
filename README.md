# Bot Inteligente de Seguros – MVP (v1.0)

Este proyecto implementa un **Bot Inteligente de Seguros** utilizando **Amazon Bedrock**, **Pinecone** y una interfaz web en **Streamlit**, desplegado mediante **Docker Compose**. Permite consultar información sobre productos de seguros almacenados en formato JSON y sincronizados automáticamente en una base de conocimiento vectorial.

---

## Arquitectura General

**Componentes principales:**

- **Frontend:** Streamlit – Interfaz tipo chatbot para consultas.
- **Backend:** FastAPI – API que gestiona comunicación y streaming con Bedrock Agent.
- **Agente (Bedrock):** Modelo Claude 3 Sonnet/Haiku conectado a una base vectorial (Pinecone).
- **Base vectorial:** Pinecone (Free Tier) – Contiene embeddings de los JSON de productos.
- **Almacenamiento:** Amazon S3 – Archivos JSON fuente de conocimiento.
- **Lambda Autosync:** Sincroniza la base de conocimiento Bedrock cuando se sube un nuevo JSON.
- **Infraestructura:** EC2 Ubuntu 24.04 + Docker Compose.

---

## Estructura del Proyecto

```bash
📂 project-root/
├── api/                   # Backend FastAPI
│   ├── main.py
│   ├── requirements.txt
│   └── Dockerfile
├── streamlit/             # Frontend chatbot
│   ├── app.py
│   ├── requirements.txt
│   └── Dockerfile
├── docker-compose.yml     # Orquestador de servicios
├── .env                   # Variables de entorno
└── README.md              # Este archivo
```

---

## Instalación y despliegue

### Requisitos previos
- Ubuntu 24.04 (o similar)
- Docker Engine + Docker Compose
- IAM Role o credenciales con permisos `bedrock-agent-runtime:InvokeAgent`
- Bucket S3 con JSONs de productos

### Clonar el repositorio
```bash
git clone <URL_DEL_REPO>
cd <carpeta-del-repo>
```

### Crear archivo `.env`
```bash
cat > .env << 'EOF'
# --- Backend (API) ---
AWS_ACCESS_KEY_ID=
AWS_SECRET_ACCESS_KEY=
AWS_REGION=
AGENT_ID=
AGENT_ALIAS_ID=

# --- Frontend (Streamlit) ---
API_STREAM_URL=http://api:8000/query-stream
EOF
```

### Construir y ejecutar los servicios
```bash
docker compose up -d --build
```

Verifica:
```bash
docker compose ps
docker compose logs -f api
```

### Acceder al bot
Abre tu navegador en:
```
http://<PUBLIC_IP_DE_TU_EC2>:8501
```

---

## Uso del bot

El usuario puede ingresar preguntas en lenguaje natural, por ejemplo:

- `¿Cuáles son las coberturas del producto SEGURO GENERAL 01?`
- `¿Qué productos hay disponibles?`
- `¿Hasta qué edad puedo contratar el SEGURO VIDA 02?`

El bot consulta el agente de Bedrock, quien recupera información desde Pinecone y responde citando las fuentes correspondientes.

---

## Sincronización automática

Cada vez que se sube un nuevo archivo `.json` al bucket S3, la **Lambda Autosync** ejecuta `start_ingestion_job()` sobre la base de conocimiento de Bedrock, manteniendo el conocimiento actualizado sin intervención manual.

**Variables esperadas en la Lambda:**
```bash
KNOWLEDGE_BASE_ID=kb-xxxxxx
DATA_SOURCE_ID=ds-xxxxxx
AWS_REGION=us-east-1
```

---

## Tecnologías utilizadas
- **Amazon Bedrock** – Claude 3 Sonnet (RAG + agente conversacional)
- **Pinecone** – Base vectorial para almacenamiento de embeddings
- **FastAPI** – API backend para consulta al agente
- **Streamlit** – Interfaz web tipo chatbot
- **AWS Lambda + S3** – Sincronización automática del conocimiento
- **Docker Compose** – Orquestación y despliegue en EC2

---

## Estructura de los archivos JSON
Cada producto tiene su propio archivo `.json` con campos normalizados:

```json
{
  "product_id": "SEGURO_GENERAL_01",
  "name_commercial": "SEGURO GENERAL 01",
  "vigencias_disponibles": ["Trimestral", "Semestral", "Anual"],
  "plans": [...],
  "chunks": [...]
}
```

También se incluye un archivo adicional `catalogo_productos_v1.json` con la lista de todos los productos disponibles.

---

## 🧾 Comandos útiles
```bash
# Ver logs
docker compose logs -f api

# Reiniciar servicios
docker compose restart

# Actualizar el código y reconstruir
git pull
docker compose up -d --build
```

---

## Limitaciones del MVP
- Sin autenticación ni gestión de usuarios.
- Pinecone en modo gratuito (rendimiento limitado).
- Sin métricas ni dashboard.
- Lambda Autosync no muestra estado del proceso de ingesta.
- Solo lectura: no permite modificar productos desde el chat.

---

## Próximos pasos
- Agregar API Gateway y Lambda de invocación directa a Bedrock.
- Implementar seguridad con autenticación JWT o IAM.
- Extender RAG a documentos PDF (OCR con Textract).
- Desplegar pipeline CI/CD.
- Migrar a OpenSearch Serverless o ChromaDB local.

---

## 👨‍💻 Autor
**Santiago Magallanes** – Consultor en IA y Análisis de Datos  
Lima, Perú – 2025
