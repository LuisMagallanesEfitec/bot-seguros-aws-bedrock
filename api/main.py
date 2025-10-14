from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import StreamingResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
import boto3, os, json, time, logging, sys
from botocore.exceptions import ClientError
import re


# --- Logging ---
LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO").upper()
logging.basicConfig(
    level=getattr(logging, LOG_LEVEL, logging.INFO),
    format="%(asctime)s %(levelname)s [api] %(message)s",
    stream=sys.stdout,
)
log = logging.getLogger("api")

AWS_REGION = os.environ.get("AWS_REGION", "us-east-1")
AGENT_ID = os.environ.get("AGENT_ID", "")              # p.ej. NEZQUCZQPK
AGENT_ALIAS_ID = os.environ.get("AGENT_ALIAS_ID", "")  # opcional

bedrock_agent_rt = boto3.client("bedrock-agent-runtime", region_name=AWS_REGION)

app = FastAPI(title="Bedrock Agent FastAPI (stream only)")
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"]
)


_MOJI_PATTERNS = ("Ã", "Â", "â", "€", "¢", "™")
_LATIN_RANGE = re.compile(r"[\u00C0-\u017F]")  # letras latinas acentuadas

def _unescape_basic(s: str) -> str:
    # Sólo los escapes comunes que vemos llegar literalmente
    s = s.replace("\\r", "")
    s = s.replace("\\n", "\n")
    s = s.replace("\\t", "\t")
    # \uXXXX -> carácter
    def _u(m): return chr(int(m.group(1), 16))
    return re.sub(r"\\u([0-9a-fA-F]{4})", _u, s)

def _looks_mojibake(s: str) -> bool:
    return any(p in s for p in _MOJI_PATTERNS)

def _maybe_fix_mojibake(s: str) -> str:
    # Intenta la conversión clásica: mojibake latin1->utf8
    try:
        fixed = s.encode("latin1", "ignore").decode("utf-8", "ignore")
        # Acepta el fix sólo si realmente aparecen letras latinas acentuadas
        if _LATIN_RANGE.search(fixed) and (fixed.count("Ã") + fixed.count("Â") + fixed.count("â")) < (s.count("Ã") + s.count("Â") + s.count("â")):
            return fixed
    except Exception:
        pass
    return s  # no mejorar: deja tal cual

def _sanitize_chunk(text: str) -> str:
    if not isinstance(text, str):
        text = str(text)

    t = text

    # 1) Desescapar sólo si vienen secuencias literales
    if "\\n" in t or "\\t" in t or "\\u" in t or "\\r" in t:
        t = _unescape_basic(t)

    # 2) Reparar mojibake sólo si hay señales claras
    if _looks_mojibake(t):
        t = _maybe_fix_mojibake(t)

    return t


def _iter_agent_text(resp: dict):
    """Emite solo texto desde chunk.bytes. Soporta 'chunk' y 'completion' (EventStream)."""
    if isinstance(resp, dict):
        log.info("invoke_agent response keys: %s", list(resp.keys()))

    # 1) Respuesta única
    if "chunk" in resp and isinstance(resp["chunk"], dict):
        b = resp["chunk"].get("bytes")
        if isinstance(b, (bytes, bytearray)):
            yield b.decode("utf-8")
        elif isinstance(b, str):
            yield b

    # 2) Event stream (completion)
    comp = resp.get("completion")
    if comp is not None:
        try:
            for ev in comp:
                if isinstance(ev, dict):
                    ch = ev.get("chunk")
                    if isinstance(ch, dict):
                        b = ch.get("bytes")
                        if isinstance(b, (bytes, bytearray)):
                            yield b.decode("utf-8")
                        elif isinstance(b, str):
                            yield b
                    else:
                        for k in ("bytes", "payload", "body", "content", "text"):
                            if k in ev:
                                v = ev[k]
                                if isinstance(v, (bytes, bytearray)):
                                    yield v.decode("utf-8")
                                elif isinstance(v, str):
                                    yield v
                else:
                    for attr in ("chunk","bytes","payload","body","content","text"):
                        if hasattr(ev, attr):
                            v = getattr(ev, attr)
                            if isinstance(v, dict) and "bytes" in v:
                                b = v["bytes"]
                                yield b.decode("utf-8") if isinstance(b, (bytes, bytearray)) else str(b)
                            elif isinstance(v, (bytes, bytearray)):
                                yield v.decode("utf-8")
                            elif isinstance(v, str):
                                yield v
        except TypeError:
            log.warning("'completion' not iterable (type=%s)", type(comp))

@app.get("/health")
async def health():
    try:
        who = boto3.client("sts").get_caller_identity()
        return {"ok": True, "region": AWS_REGION, "agent_id": AGENT_ID, "caller": who}
    except Exception as e:
        log.exception("health error")
        return JSONResponse({"ok": False, "error": str(e)}, status_code=500)


@app.post("/query-stream")
async def query_stream(request: Request):
    body = await request.json()
    log.info("POST /query-stream body=%s", body)

    question = (body.get("question") or "").strip()
    if not question:
        raise HTTPException(400, "missing 'question'")

    session_id = body.get("session_id", "session-demo-1")
    kwargs = {"agentId": AGENT_ID, "sessionId": session_id, "inputText": question}
    if AGENT_ALIAS_ID:
        kwargs["agentAliasId"] = AGENT_ALIAS_ID




    def generator():
        try:
            log.info("Invoking Agent: id=%s alias=%s region=%s", AGENT_ID, AGENT_ALIAS_ID, AWS_REGION)
            resp = bedrock_agent_rt.invoke_agent(**kwargs)
            any_chunk = False
            for chunk_txt in _iter_agent_text(resp):
                any_chunk = True
                clean = _sanitize_chunk(chunk_txt)
                # evita duplicar saltos artificialmente
                yield clean
                time.sleep(0.005)
            if not any_chunk:
                log.warning("No chunks received from agent.")
                yield "[warn] No chunks received.\n"
            yield "\n"
        except ClientError as e:
            log.exception("InvokeAgent ClientError")
            yield f"[error] {e}\n"
        except Exception as e:
            log.exception("InvokeAgent error")
            yield f"[error] {e}\n"
            try:
                log.info("Invoking Agent: id=%s alias=%s region=%s", AGENT_ID, AGENT_ALIAS_ID, AWS_REGION)
                resp = bedrock_agent_rt.invoke_agent(**kwargs)
                any_chunk = False
                for chunk_txt in _iter_agent_text(resp):
                    any_chunk = True
                    # --- Limpieza robusta de texto ---
                    clean = (
                        chunk_txt
                        .encode("utf-8", "ignore").decode("unicode_escape")  # interpreta \n, \t, \u00f3, etc.
                        .replace("\\\\", "\\")  # quita escapes dobles residuales
                        .replace("\r", "")      # elimina retornos de carro
                    )
                    yield clean
                    time.sleep(0.005)
                if not any_chunk:
                    log.warning("No chunks received from agent.")
                    yield "[warn] No chunks received.\n"
                yield "\n"
            except ClientError as e:
                log.exception("InvokeAgent ClientError")
                yield f"[error] {e}\n"
            except Exception as e:
                log.exception("InvokeAgent error")
                yield f"[error] {e}\n"


    headers = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    return StreamingResponse(generator(),    media_type="text/plain; charset=utf-8", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},)
