import os
import requests
import streamlit as st

API_STREAM_URL = os.environ.get("API_STREAM_URL", "http://api:8000/query-stream")

st.set_page_config(page_title="Bot Seguros", layout="centered")

# --- Estilos: evita scroll horizontal y ajusta burbujas ---
st.markdown("""
<style>
/* Contenedor principal: evita overflow horizontal */
.stApp { overflow-x: hidden; }

/* Burbujas más legibles */
.chat-bubble {
  background: #f6f8fb;
  border: 1px solid #eef1f6;
  border-radius: 14px;
  padding: 10px 12px;
  line-height: 1.45;
  word-wrap: break-word;
  overflow-wrap: anywhere;
}
.chat-bubble.assistant {
  background: #f0f7ff;
  border-color: #e0ecff;
}
.chat-bubble.user {
  background: #f7f7f8;
  border-color: #ececf1;
}
</style>
""", unsafe_allow_html=True)

st.title("🤖 Bot de Seguros (Streaming)")

# Historial de chat en sesión
if "messages" not in st.session_state:
    st.session_state.messages = []  # cada item: {"role": "user"|"assistant", "content": str}

# Botón para limpiar chat
cols = st.columns([2, 1, 6])
with cols[0]:
    if st.button("🧹 Limpiar chat"):
        st.session_state.messages = []
        st.rerun()

# Render de historial (de arriba hacia abajo)
for msg in st.session_state.messages:
    with st.chat_message("user" if msg["role"] == "user" else "assistant"):
        css_class = "user" if msg["role"] == "user" else "assistant"
        st.markdown(f'<div class="chat-bubble {css_class}">{msg["content"]}</div>', unsafe_allow_html=True)

# Entrada de usuario (solo pregunta)
prompt = st.chat_input("Escribe tu pregunta…")

if prompt:
    # Guarda el mensaje del usuario y muéstralo
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(f'<div class="chat-bubble user">{prompt}</div>', unsafe_allow_html=True)

    # Placeholder para la respuesta del asistente (streaming)
    with st.chat_message("assistant"):
        placeholder = st.empty()
        acc = ""
        # Indicador de "escribiendo…"
        typing = st.empty()
        typing.markdown("⌛ _El agente está escribiendo…_")

        try:
            # Llamada streaming
            with requests.post(API_STREAM_URL,
                               json={"question": prompt},
                               stream=True,
                               timeout=90) as r:
                r.raise_for_status()
                got_any = False
                # iter_content no requiere \n; va mostrando a medida que llegan bytes
                for chunk in r.iter_content(chunk_size=1024, decode_unicode=True):
                    if not chunk:
                        continue
                    got_any = True
                    acc += chunk
                    # Pinta progresivo
                    placeholder.markdown(f'<div class="chat-bubble assistant">{acc}</div>', unsafe_allow_html=True)

                if not got_any:
                    # Fallback si un proxy bufferiza todo
                    text = r.text
                    acc += text
                    placeholder.markdown(f'<div class="chat-bubble assistant">{acc}</div>', unsafe_allow_html=True)

            typing.empty()  # quita "escribiendo…"

            # Persistir respuesta en historial
            st.session_state.messages.append({"role": "assistant", "content": acc})

        except requests.RequestException as e:
            typing.empty()
            error_msg = f"❌ Error en streaming: {e}"
            placeholder.markdown(f'<div class="chat-bubble assistant">{error_msg}</div>', unsafe_allow_html=True)
            st.session_state.messages.append({"role": "assistant", "content": error_msg})
