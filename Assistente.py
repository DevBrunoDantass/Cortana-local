import json
import math
import os
import re
import threading
from datetime import datetime
import requests
import customtkinter as ctk


OLLAMA_BASE = "http://localhost:11434"
OLLAMA_CHAT_URL = f"{OLLAMA_BASE}/api/chat"
OLLAMA_TAGS_URL = f"{OLLAMA_BASE}/api/tags"
MODELO_PADRAO = "llama3.2"
ARQUIVO_MEMORIA = "memoria.json"

SYSTEM_PROMPT = """Você é Cortana, umA assistente pessoal de IA rodando localmente.
Fale português do Brasil de forma clara, inteligente, prestativa e com humor sutil.
Use os dados do usuário fornecidos no contexto quando forem relevantes, sem inventar fatos."""

# Paleta HUD Futurista
COR_FUNDO = "#060A12"
COR_PAINEL = "#0B1221"
COR_CARD = "#101B30" 
COR_CARD_USER = "#162544"
COR_CIANO = "#00E5FF"
COR_CIANO_ESCURO = "#007A8C"
COR_ALERTA = "#FFB300"
COR_ERRO = "#FF4D6D"
COR_TEXTO = "#E6F1FF"
COR_SUBTEXTO = "#7F9BB8"
PLACEHOLDER_TEXTO = "Transmitir comando ao C.O.R.T.A.N.A... (Shift+Enter para nova linha)"


class JarvisEngine:
    def __init__(self, modelo=MODELO_PADRAO, arquivo_memoria=ARQUIVO_MEMORIA):
        self.modelo = modelo
        self.arquivo_memoria = arquivo_memoria
        self.memoria = self._carregar_memoria()
        self.historico = []
        self.cancelar_evento = threading.Event()

    def _carregar_memoria(self):
        if os.path.exists(self.arquivo_memoria):
            try:
                with open(self.arquivo_memoria, "r", encoding="utf-8") as f:
                    dados = json.load(f)
                    return dados if isinstance(dados, dict) else {}
            except Exception:
                return {}
        return {}

    def salvar_memoria(self):
        with open(self.arquivo_memoria, "w", encoding="utf-8") as f:
            json.dump(self.memoria, f, ensure_ascii=False, indent=4)

    def remover_memoria(self, chave, valor_nota=None):
        if chave == "notas" and valor_nota is not None:
            notas = self.memoria.get("notas", [])
            if valor_nota in notas:
                notas.remove(valor_nota)
            if not notas:
                self.memoria.pop("notas", None)
        else:
            self.memoria.pop(chave, None)
        self.salvar_memoria()

    def listar_modelos(self):
        try:
            resp = requests.get(OLLAMA_TAGS_URL, timeout=2)
            resp.raise_for_status()
            modelos = [m["name"] for m in resp.json().get("models", [])]
            return modelos or [self.modelo]
        except Exception:
            return [self.modelo]

    @staticmethod
    def normalizar(texto):
        texto = texto.lower().strip()
        subs = {
            "vc": "você", "voce": "você", "q": "qual", "eh": "é",
            "tb": "também", "tbm": "também", "td": "tudo",
            "pq": "porque", "hj": "hoje",
        }
        for antigo, novo in subs.items():
            texto = re.sub(rf"\b{antigo}\b", novo, texto)
        return texto

    @staticmethod
    def _extrair(texto, padroes):
        for padrao in padroes:
            m = re.search(padrao, texto, re.IGNORECASE)
            if m:
                return m.group(1).strip().rstrip(".!?,")
        return None

    def aprender_fato(self, pergunta):
        texto = self.normalizar(pergunta)

        nome = self._extrair(texto, [
            r"(?:meu nome é|me chamo|pode me chamar de)\s+([a-zà-ú\s]{2,40})",
        ])
        if nome:
            self.memoria["nome"] = nome.title()
            self.salvar_memoria()
            return f"Entendido. Vou lembrar que seu nome é {self.memoria['nome']}."

        idade = self._extrair(texto, [
            r"(?:tenho|eu tenho|minha idade é)\s+(\d{1,3})\s*anos?",
        ])
        if idade:
            self.memoria["idade"] = idade
            self.salvar_memoria()
            return f"Anotado: você tem {idade} anos."

        cidade = self._extrair(texto, [
            r"(?:moro em|eu moro em|minha cidade é|sou de|sou do|sou da)\s+([a-zà-ú\s\-]{2,50})",
        ])
        if cidade:
            self.memoria["cidade"] = cidade.title()
            self.salvar_memoria()
            return f"Anotado: você está em {self.memoria['cidade']}."

        profissao = self._extrair(texto, [
            r"(?:trabalho como|minha profissão é|sou um|sou uma)\s+([a-zà-ú\s\-]{2,50})",
        ])
        if profissao:
            self.memoria["profissao"] = profissao
            self.salvar_memoria()
            return f"Anotado: você trabalha como {profissao}."

        m_lembre = re.match(r"^(?:lembre[- ]?se que|lembre que)\s+(.+)$", texto)
        if m_lembre:
            fato = m_lembre.group(1).strip().rstrip(".!?")
            notas = self.memoria.setdefault("notas", [])
            if fato not in notas:
                notas.append(fato)
                self.salvar_memoria()
            return f"Guardado na memória: {fato}."

        return None

    def resumo_memoria(self):
        if not self.memoria:
            return ""
        linhas = []
        for k, v in self.memoria.items():
            if k == "notas" and isinstance(v, list):
                for item in v:
                    linhas.append(f"- Nota: {item}")
            else:
                linhas.append(f"- {k.capitalize()}: {v}")
        return "\n".join(linhas)

    def _montar_mensagens(self, pergunta):
        contexto = ""
        resumo = self.resumo_memoria()
        if resumo:
            contexto = "\n\nDados conhecidos do usuário:\n" + resumo

        mensagens = [{"role": "system", "content": SYSTEM_PROMPT + contexto}]
        mensagens.extend(self.historico[-20:])
        mensagens.append({"role": "user", "content": pergunta})
        return mensagens

    def responder_stream(self, pergunta, temperatura, on_token, on_done, on_error):
        self.cancelar_evento.clear()

        fato_salvo = self.aprender_fato(pergunta)
        if fato_salvo:
            self.historico.append({"role": "user", "content": pergunta})
            self.historico.append({"role": "assistant", "content": fato_salvo})
            on_token(fato_salvo)
            on_done(fato_salvo, None)
            return

        payload = {
            "model": self.modelo,
            "messages": self._montar_mensagens(pergunta),
            "stream": True,
            "options": {"temperature": temperatura},
        }

        try:
            resposta_completa = []
            tokens_por_seg = None

            with requests.post(OLLAMA_CHAT_URL, json=payload, stream=True, timeout=120) as resp:
                resp.raise_for_status()
                for linha in resp.iter_lines(decode_unicode=True):
                    if self.cancelar_evento.is_set():
                        resposta_completa.append("\n[Geração interrompida]")
                        break
                    if not linha:
                        continue
                    dado = json.loads(linha)
                    trecho = dado.get("message", {}).get("content", "")
                    if trecho:
                        resposta_completa.append(trecho)
                        on_token(trecho)
                    if dado.get("done"):
                        eval_count = dado.get("eval_count", 0)
                        eval_dur = dado.get("eval_duration", 0)
                        if eval_count and eval_dur:
                            tokens_por_seg = eval_count / (eval_dur / 1e9)
                        break

            texto_final = "".join(resposta_completa)
            self.historico.append({"role": "user", "content": pergunta})
            self.historico.append({"role": "assistant", "content": texto_final})
            self.historico[:] = self.historico[-20:]
            on_done(texto_final, tokens_por_seg)

        except requests.exceptions.ConnectionError:
            on_error("Offline: verifique se o Ollama está rodando em localhost:11434.")
        except Exception as e:
            on_error(f"Falha no núcleo: {e}")


class ArcReactorWidget(ctk.CTkCanvas):
    def __init__(self, master, size=54, **kwargs):
        super().__init__(
            master, width=size, height=size,
            bg=COR_PAINEL, highlightthickness=0, **kwargs
        )
        self.size = size
        self.angulo = 0.0
        self.ativo = False
        self._desenhar()

    def set_ativo(self, ativo: bool):
        self.ativo = ativo

    def _desenhar(self):
        self.delete("all")
        c = self.size / 2
        cor = COR_ALERTA if self.ativo else COR_CIANO
        velocidade = 7.5 if self.ativo else 1.5
        pulso = math.sin(math.radians(self.angulo * 2)) * (2.5 if self.ativo else 1.0)

        for i in range(3):
            inicio = self.angulo + i * 120
            self.create_arc(
                4, 4, self.size - 4, self.size - 4,
                start=inicio, extent=75, style="arc", outline=cor, width=2
            )

        for i in range(2):
            inicio = -self.angulo * 1.4 + i * 180
            self.create_arc(
                11, 11, self.size - 11, self.size - 11,
                start=inicio, extent=110, style="arc", outline=COR_CIANO_ESCURO, width=2
            )

        r = 7 + pulso
        self.create_oval(c - r, c - r, c + r, c + r, fill=cor, outline="")

        self.angulo = (self.angulo + velocidade) % 360
        self.after(35, self._desenhar)


class JarvisHUDApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("C.O.R.T.A.N.A // HUD v3.0")
        self.geometry("1040x680")
        self.minsize(880, 560)
        ctk.set_appearance_mode("dark")
        self.configure(fg_color=COR_FUNDO)

        self.engine = JarvisEngine()
        self.gerando = False
        self.label_streaming = None
        self.texto_streaming = ""
        self.tem_placeholder = False

        self._construir_ui()
        self._atualizar_painel_memoria()
        self._adicionar_bolha("CORTANA", "Sistemas inicializados. Pronto para comandos.", sistema=True)

    def _construir_ui(self):
        top = ctk.CTkFrame(self, fg_color=COR_PAINEL, border_width=1, border_color=COR_CIANO_ESCURO, corner_radius=12)
        top.pack(fill="x", padx=14, pady=(14, 8))

        self.reactor = ArcReactorWidget(top, size=52)
        self.reactor.pack(side="left", padx=(12, 8), pady=6)

        titulo_box = ctk.CTkFrame(top, fg_color="transparent")
        titulo_box.pack(side="left", padx=4)

        ctk.CTkLabel(
            titulo_box, text="C.O.R.T.A.N.A  //  CORE INTERFACE",
            font=("Consolas", 17, "bold"), text_color=COR_CIANO
        ).pack(anchor="w")

        self.lbl_status = ctk.CTkLabel(
            titulo_box, text="● ONLINE  |  IDLE",
            font=("Consolas", 11), text_color=COR_SUBTEXTO
        )
        self.lbl_status.pack(anchor="w")

        modelos = self.engine.listar_modelos()
        self.combo_modelo = ctk.CTkComboBox(
            top, values=modelos, command=self._trocar_modelo, width=180,
            fg_color=COR_CARD, border_color=COR_CIANO_ESCURO, button_color=COR_CIANO_ESCURO
        )
        self.combo_modelo.set(self.engine.modelo if self.engine.modelo in modelos else modelos[0])
        self.combo_modelo.pack(side="right", padx=(6, 14))

        self.seg_modo = ctk.CTkSegmentedButton(
            top, values=["Preciso", "Equilibrado", "Criativo"],
            selected_color=COR_CIANO_ESCURO, fg_color=COR_CARD
        )
        self.seg_modo.set("Equilibrado")
        self.seg_modo.pack(side="right", padx=8)

        corpo = ctk.CTkFrame(self, fg_color="transparent")
        corpo.pack(fill="both", expand=True, padx=14, pady=4)

        col_chat = ctk.CTkFrame(corpo, fg_color=COR_PAINEL, border_width=1, border_color="#1A2B4C", corner_radius=12)
        col_chat.pack(side="left", fill="both", expand=True, padx=(0, 8))

        self.scroll_chat = ctk.CTkScrollableFrame(col_chat, fg_color="transparent")
        self.scroll_chat.pack(fill="both", expand=True, padx=10, pady=(10, 4))

        chips_frame = ctk.CTkFrame(col_chat, fg_color="transparent")
        chips_frame.pack(fill="x", padx=10, pady=(2, 4))

        sugestoes = [
            "O que você sabe sobre mim?",
            "Resuma nossa conversa",
            "Me dê 3 ideias de projeto Python",
        ]
        for sug in sugestoes:
            ctk.CTkButton(
                chips_frame, text=sug, height=26, font=("Segoe UI", 11),
                fg_color=COR_CARD, hover_color="#1B2E52",
                border_width=1, border_color="#223A66", text_color=COR_TEXTO,
                command=lambda s=sug: self._usar_sugestao(s)
            ).pack(side="left", padx=(0, 6))

        # Barra Inferior de Entrada com quebra de linha automática
        bottom = ctk.CTkFrame(col_chat, fg_color=COR_CARD, corner_radius=10)
        bottom.pack(fill="x", padx=10, pady=(4, 10))

        self.entrada = ctk.CTkTextbox(
            bottom,
            height=38,
            wrap="word",
            font=("Segoe UI", 13),
            fg_color="transparent",
            border_width=0,
            text_color=COR_TEXTO,
        )
        self.entrada.pack(side="left", fill="x", expand=True, padx=(12, 8), pady=8)
        self.entrada.bind("<FocusIn>", self._ao_focar_entrada)
        self.entrada.bind("<FocusOut>", self._ao_desfocar_entrada)
        self.entrada.bind("<Return>", self._on_return)
        self.entrada.bind("<Shift-Return>", self._on_shift_return)
        self.entrada.bind("<KeyRelease>", self._ajustar_altura_entrada)
        self._ativar_placeholder()

        self.btn_parar = ctk.CTkButton(
            bottom, text="Parar", width=70, fg_color="#3D1724", hover_color=COR_ERRO,
            text_color="#FF9EB0", state="disabled", command=self._parar_geracao
        )
        self.btn_parar.pack(side="right", padx=(4, 10))

        self.btn_enviar = ctk.CTkButton(
            bottom, text="Enviar ➤", width=95, fg_color=COR_CIANO_ESCURO,
            hover_color=COR_CIANO, text_color="#FFFFFF", font=("Segoe UI", 13, "bold"),
            command=self._enviar
        )
        self.btn_enviar.pack(side="right", padx=4)

        sidebar = ctk.CTkFrame(corpo, width=270, fg_color=COR_PAINEL, border_width=1, border_color="#1A2B4C", corner_radius=12)
        sidebar.pack(side="right", fill="y")
        sidebar.pack_propagate(False)

        ctk.CTkLabel(
            sidebar, text="TELEMETRIA", font=("Consolas", 13, "bold"), text_color=COR_CIANO
        ).pack(anchor="w", padx=14, pady=(12, 4))

        self.lbl_telemetria = ctk.CTkLabel(
            sidebar, text="Velocidade: -- tok/s\nHistórico: 0 msgs",
            font=("Consolas", 11), text_color=COR_SUBTEXTO, justify="left"
        )
        self.lbl_telemetria.pack(anchor="w", padx=14, pady=(0, 8))

        ctk.CTkButton(
            sidebar, text="Limpar Histórico", height=28, fg_color=COR_CARD,
            hover_color="#1B2E52", command=self._limpar_chat
        ).pack(fill="x", padx=14, pady=(0, 12))

        ctk.CTkLabel(
            sidebar, text="BANCO DE MEMÓRIA", font=("Consolas", 13, "bold"), text_color=COR_CIANO
        ).pack(anchor="w", padx=14, pady=(4, 4))

        self.scroll_memoria = ctk.CTkScrollableFrame(sidebar, fg_color="transparent")
        self.scroll_memoria.pack(fill="both", expand=True, padx=8, pady=(0, 10))

    # ==================== CONTROLE DA CAIXA DE TEXTO ====================

    def _ativar_placeholder(self):
        self.entrada.delete("1.0", "end")
        self.entrada.insert("1.0", PLACEHOLDER_TEXTO)
        self.entrada.configure(text_color=COR_SUBTEXTO, height=38)
        self.tem_placeholder = True

    def _ao_focar_entrada(self, _event=None):
        if self.tem_placeholder:
            self.entrada.delete("1.0", "end")
            self.entrada.configure(text_color=COR_TEXTO)
            self.tem_placeholder = False

    def _ao_desfocar_entrada(self, _event=None):
        if not self.entrada.get("1.0", "end-1c").strip():
            self._ativar_placeholder()

    def _on_return(self, _event):
        self._enviar()
        return "break"

    def _on_shift_return(self, _event):
        if self.tem_placeholder:
            self._ao_focar_entrada()
        self.entrada.insert("insert", "\n")
        self.after(10, self._ajustar_altura_entrada)
        return "break"

    def _ajustar_altura_entrada(self, _event=None):
        conteudo = self.entrada.get("1.0", "end-1c")
        if self.tem_placeholder or not conteudo:
            self.entrada.configure(height=38)
            return

        linhas_visuais = int(self.entrada._textbox.count("1.0", "end-1c", "displaylines")[0])
        linhas_limitadas = max(1, min(linhas_visuais, 5))
        nova_altura = 20 + (linhas_limitadas * 20)
        self.entrada.configure(height=nova_altura)

    def _obter_mensagem_entrada(self):
        if self.tem_placeholder:
            return ""
        return self.entrada.get("1.0", "end-1c").strip()

    def _limpar_entrada(self):
        self.entrada.delete("1.0", "end")
        self.entrada.configure(height=38)
        if self.focus_get() != self.entrada._textbox:
            self._ativar_placeholder()
        else:
            self.tem_placeholder = False
            self.entrada.configure(text_color=COR_TEXTO)

    # ==================== LÓGICA DE INTERFACE ====================

    def _temperatura_atual(self):
        mapa = {"Preciso": 0.2, "Equilibrado": 0.7, "Criativo": 1.1}
        return mapa.get(self.seg_modo.get(), 0.7)

    def _trocar_modelo(self, novo_modelo):
        self.engine.modelo = novo_modelo
        self._adicionar_bolha("CORTANA", f"Núcleo alterado para o modelo `{novo_modelo}`.", sistema=True)

    def _usar_sugestao(self, texto):
        if self.gerando:
            return
        self._ao_focar_entrada()
        self.entrada.insert("1.0", texto)
        self._ajustar_altura_entrada()
        self._enviar()

    def _limpar_chat(self):
        if self.gerando:
            return
        self.engine.historico.clear()
        for w in self.scroll_chat.winfo_children():
            w.destroy()
        self._atualizar_telemetria(None)
        self._adicionar_bolha("CORTANA", "Memória de curto prazo limpa.", sistema=True)

    def _atualizar_telemetria(self, tok_s):
        vel = f"{tok_s:.1f} tok/s" if tok_s else "-- tok/s"
        self.lbl_telemetria.configure(
            text=f"Velocidade: {vel}\nHistórico: {len(self.engine.historico)} msgs"
        )

    def _atualizar_painel_memoria(self):
        for w in self.scroll_memoria.winfo_children():
            w.destroy()

        if not self.engine.memoria:
            ctk.CTkLabel(
                self.scroll_memoria, text="Nenhum registro salvo.\nDiga: 'meu nome é...' ou\n'lembre-se que...'",
                font=("Segoe UI", 11), text_color=COR_SUBTEXTO, justify="left"
            ).pack(anchor="w", padx=6, pady=6)
            return

        for chave, valor in self.engine.memoria.items():
            if chave == "notas" and isinstance(valor, list):
                for nota in valor:
                    self._criar_card_memoria("Nota", nota, lambda n=nota: self._deletar_item_memoria("notas", n))
            else:
                self._criar_card_memoria(chave.capitalize(), str(valor), lambda k=chave: self._deletar_item_memoria(k))

    def _criar_card_memoria(self, titulo, valor, on_delete):
        card = ctk.CTkFrame(self.scroll_memoria, fg_color=COR_CARD, corner_radius=8, border_width=1, border_color="#1F355E")
        card.pack(fill="x", pady=3, padx=2)

        info = ctk.CTkLabel(
            card, text=f"{titulo}: {valor}", font=("Segoe UI", 11),
            text_color=COR_TEXTO, wraplength=185, justify="left"
        )
        info.pack(side="left", padx=8, pady=6, fill="x", expand=True)

        ctk.CTkButton(
            card, text="×", width=24, height=24, fg_color="transparent",
            hover_color="#3D1724", text_color=COR_SUBTEXTO, command=on_delete
        ).pack(side="right", padx=4)

    def _deletar_item_memoria(self, chave, nota=None):
        self.engine.remover_memoria(chave, nota)
        self._atualizar_painel_memoria()

    def _copiar_texto(self, texto):
        self.clipboard_clear()
        self.clipboard_append(texto)
        self.lbl_status.configure(text="● TEXTO COPIADO PARA ÁREA DE TRANSFERÊNCIA", text_color=COR_CIANO)
        self.after(2000, lambda: self.lbl_status.configure(text="● ONLINE  |  IDLE", text_color=COR_SUBTEXTO))

    def _adicionar_bolha(self, autor, texto, sistema=False, streaming=False):
        eh_user = autor == "VOCÊ"
        hora = datetime.now().strftime("%H:%M")

        wrapper = ctk.CTkFrame(self.scroll_chat, fg_color="transparent")
        wrapper.pack(fill="x", pady=5)

        bolha = ctk.CTkFrame(
            wrapper,
            fg_color=COR_CARD_USER if eh_user else COR_CARD,
            border_width=1,
            border_color="#2D4B85" if eh_user else (COR_CIANO_ESCURO if not sistema else "#233554"),
            corner_radius=12,
        )
        bolha.pack(side="right" if eh_user else "left", padx=6, ipadx=6, ipady=4)

        header = ctk.CTkFrame(bolha, fg_color="transparent")
        header.pack(fill="x", padx=10, pady=(4, 0))

        ctk.CTkLabel(
            header,
            text=f"{autor}  •  {hora}",
            font=("Consolas", 10, "bold"),
            text_color="#8AB4F8" if eh_user else COR_CIANO,
        ).pack(side="left")

        lbl_conteudo = ctk.CTkLabel(
            bolha,
            text=texto,
            font=("Segoe UI", 13),
            text_color=COR_TEXTO,
            wraplength=540,
            justify="left",
        )
        lbl_conteudo.pack(anchor="w", padx=10, pady=(2, 6))

        if not eh_user and not sistema:
            btn_copiar = ctk.CTkButton(
                header, text="Copiar", width=52, height=20, font=("Segoe UI", 10),
                fg_color="transparent", hover_color="#1B2E52", text_color=COR_SUBTEXTO,
                command=lambda: self._copiar_texto(lbl_conteudo.cget("text"))
            )
            btn_copiar.pack(side="right", padx=(12, 0))

        self.after(20, lambda: self.scroll_chat._parent_canvas.yview_moveto(1.0))

        if streaming:
            self.label_streaming = lbl_conteudo
            self.texto_streaming = ""

    def _parar_geracao(self):
        if self.gerando:
            self.engine.cancelar_evento.set()

    def _enviar(self):
        if self.gerando:
            return
        msg = self._obter_mensagem_entrada()
        if not msg:
            return

        self._limpar_entrada()
        self._adicionar_bolha("VOCÊ", msg)
        self._adicionar_bolha("CORTANA", "▌", streaming=True)

        self._set_estado_processando(True)
        temp = self._temperatura_atual()

        def on_token(trecho):
            self.after(0, lambda t=trecho: self._atualizar_stream(t))

        def on_done(final, tok_s):
            self.after(0, lambda: self._finalizar_stream(final, tok_s))

        def on_error(err):
            self.after(0, lambda e=err: self._finalizar_stream(f"[ERRO] {e}", None))

        threading.Thread(
            target=self.engine.responder_stream,
            args=(msg, temp, on_token, on_done, on_error),
            daemon=True,
        ).start()

    def _atualizar_stream(self, trecho):
        if self.label_streaming:
            self.texto_streaming += trecho
            self.label_streaming.configure(text=self.texto_streaming + " ▌")
            self.scroll_chat._parent_canvas.yview_moveto(1.0)

    def _finalizar_stream(self, texto_final, tok_s):
        if self.label_streaming:
            self.label_streaming.configure(text=texto_final)
            self.label_streaming = None
        self._set_estado_processando(False)
        self._atualizar_telemetria(tok_s)
        self._atualizar_painel_memoria()

    def _set_estado_processando(self, ativo: bool):
        self.gerando = ativo
        self.reactor.set_ativo(ativo)
        self.btn_enviar.configure(state="disabled" if ativo else "normal")
        self.btn_parar.configure(state="normal" if ativo else "disabled")
        if ativo:
            self.lbl_status.configure(text="● PROCESSANDO REQUISIÇÃO...", text_color=COR_ALERTA)
        else:
            self.lbl_status.configure(text="● ONLINE  |  IDLE", text_color=COR_SUBTEXTO)


if __name__ == "__main__":
    app = JarvisHUDApp()
    app.mainloop()