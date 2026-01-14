# relatorio_ano_ai_pro.py
# PDF premium + gráfico DISC + modo IA (OpenAI) + API FastAPI
#
# Requisitos:
#   pip install reportlab openai fastapi uvicorn
#
# CLI (offline):
#   python relatorio_ano_ai_pro.py --nome "Ana Souza" --nascimento 2009-04-18 --disc D=6 I=4 S=7 C=3 --ano 2026
#
# CLI (IA):
#   export OPENAI_API_KEY="SUA_CHAVE"
#   python relatorio_ano_ai_pro.py --nome "Ana Souza" --nascimento 2009-04-18 --disc D=6 I=4 S=7 C=3 --ano 2026 --ia on --modelo gpt-5
#
# API:
#   uvicorn relatorio_ano_ai_pro:app --reload --port 8000

from __future__ import annotations

import argparse
import datetime as dt
import io
import json
import os
import random
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    PageBreak,
    KeepTogether,
)
from reportlab.graphics.shapes import Drawing, Rect, String
from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.charts.legends import Legend
from reportlab.graphics import renderPDF

# FastAPI (API opcional)
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field


# =============================
# Utilidades (data, signo, numerologia)
# =============================

def parse_date_iso(s: str) -> dt.date:
    try:
        y, m, d = map(int, s.split("-"))
        return dt.date(y, m, d)
    except Exception as e:
        raise ValueError("Data inválida. Use YYYY-MM-DD (ex.: 2009-04-18).") from e


def zodiac_sign(birth: dt.date) -> str:
    m, d = birth.month, birth.day
    if (m == 3 and d >= 21) or (m == 4 and d <= 19):
        return "Áries"
    if (m == 4 and d >= 20) or (m == 5 and d <= 20):
        return "Touro"
    if (m == 5 and d >= 21) or (m == 6 and d <= 20):
        return "Gêmeos"
    if (m == 6 and d >= 21) or (m == 7 and d <= 22):
        return "Câncer"
    if (m == 7 and d >= 23) or (m == 8 and d <= 22):
        return "Leão"
    if (m == 8 and d >= 23) or (m == 9 and d <= 22):
        return "Virgem"
    if (m == 9 and d >= 23) or (m == 10 and d <= 22):
        return "Libra"
    if (m == 10 and d >= 23) or (m == 11 and d <= 21):
        return "Escorpião"
    if (m == 11 and d >= 22) or (m == 12 and d <= 21):
        return "Sagitário"
    if (m == 12 and d >= 22) or (m == 1 and d <= 19):
        return "Capricórnio"
    if (m == 1 and d >= 20) or (m == 2 and d <= 18):
        return "Aquário"
    return "Peixes"


def reduce_to_1_9(n: int) -> int:
    while n > 9:
        n = sum(int(ch) for ch in str(n))
    return n


def destiny_number_ndmais(birth: dt.date) -> int:
    """
    Método ND Mais:
    - soma todos os dígitos de DDMMYYYY
    - reduz até 1–9 (sem manter 11/22)
    """
    digits = f"{birth.day:02d}{birth.month:02d}{birth.year}"
    total = sum(int(d) for d in digits)
    return reduce_to_1_9(total)


def personal_year(birth: dt.date, target_year: int) -> int:
    """
    Ano Pessoal (simples e consistente com ND Mais):
    soma dígitos de DDMMYYYY (aqui YYYY é o ano alvo), reduz até 1–9.
    """
    digits = f"{birth.day:02d}{birth.month:02d}{target_year}"
    total = sum(int(d) for d in digits)
    return reduce_to_1_9(total)


# =============================
# DISC
# =============================

DISC_LETTERS = ("D", "I", "S", "C")


def parse_disc_scores(items: List[str]) -> Dict[str, int]:
    scores: Dict[str, int] = {}
    for it in items:
        m = re.match(r"^\s*([DISC])\s*=\s*(\d+)\s*$", it.upper())
        if not m:
            raise ValueError("DISC inválido. Use formato: D=6 I=4 S=7 C=3")
        k = m.group(1)
        v = int(m.group(2))
        scores[k] = v
    for k in DISC_LETTERS:
        scores.setdefault(k, 0)
    return scores


def disc_primary(scores: Dict[str, int]) -> str:
    return max(DISC_LETTERS, key=lambda k: (scores.get(k, 0), -DISC_LETTERS.index(k)))


# =============================
# Perfil + gerador offline
# =============================

@dataclass
class Profile:
    nome: str
    nascimento: dt.date
    destino: int
    ano: int
    ano_pessoal: int
    signo: str
    disc_scores: Dict[str, int]
    disc_primario: str


def seeded_rng(profile: Profile) -> random.Random:
    seed_str = f"{profile.nome}|{profile.nascimento.isoformat()}|{profile.destino}|{profile.ano}|{profile.ano_pessoal}|{profile.disc_primario}"
    seed = 0
    for ch in seed_str:
        seed = (seed * 131 + ord(ch)) % (2**32)
    return random.Random(seed)


DESTINY_THEMES = {
    1: ("Iniciativa e liderança", "começos", "coragem", "autonomia", "decisão"),
    2: ("Parcerias e sensibilidade", "diplomacia", "cooperação", "equilíbrio", "escuta"),
    3: ("Expressão e criatividade", "comunicação", "arte", "carisma", "leveza"),
    4: ("Estrutura e disciplina", "rotina", "processos", "base", "constância"),
    5: ("Mudança e liberdade", "novidade", "movimento", "experiências", "adaptabilidade"),
    6: ("Responsabilidade e cuidado", "família", "harmonia", "serviço", "compromisso"),
    7: ("Autoconhecimento e análise", "estudo", "intuição", "profundidade", "reflexão"),
    8: ("Resultados e poder pessoal", "metas", "gestão", "materialização", "autoridade"),
    9: ("Fechamentos e propósito", "desapego", "humanidade", "cura", "legado"),
}

PERSONAL_YEAR_THEMES = {
    1: ("Novo ciclo", "plantar", "iniciar", "arriscar com estratégia"),
    2: ("Alianças", "negociar", "amadurecer", "crescer em dupla/equipe"),
    3: ("Visibilidade", "criar", "aparecer", "expandir contatos"),
    4: ("Organização", "estabilizar", "planejar", "construir rotina forte"),
    5: ("Virada", "mudar", "testar", "explorar com cuidado"),
    6: ("Compromissos", "cuidar", "assumir", "equilibrar dever e prazer"),
    7: ("Revisão interna", "estudar", "refinar", "limpar excessos"),
    8: ("Colheita", "resultados", "meta e dinheiro", "liderar com responsabilidade"),
    9: ("Encerramentos", "finalizar", "desapegar", "preparar o próximo ciclo"),
}

DISC_TEXT = {
    "D": {
        "forcas": ["objetividade", "coragem para decidir", "foco em resultados", "energia para agir"],
        "riscos": ["impaciência", "tom mais duro", "pular etapas", "controle demais"],
        "melhor_estilo": "metas claras, autonomia e desafios bem definidos",
    },
    "I": {
        "forcas": ["comunicação", "otimismo", "conexões", "persuasão"],
        "riscos": ["distrações", "prometer além do possível", "falta de rotina", "buscar aprovação"],
        "melhor_estilo": "ambiente social, feedback rápido e espaço para criar",
    },
    "S": {
        "forcas": ["constância", "lealdade", "calma", "capacidade de sustentar processos"],
        "riscos": ["adiar decisões", "evitar conflitos", "zona de conforto", "absorver problemas alheios"],
        "melhor_estilo": "ritmo previsível, passos pequenos e segurança emocional",
    },
    "C": {
        "forcas": ["análise", "qualidade", "precisão", "pensamento crítico"],
        "riscos": ["perfeccionismo", "excesso de cautela", "autocrítica", "dificuldade em improvisar"],
        "melhor_estilo": "regras claras, tempo para pensar e critérios objetivos",
    },
}

SIGN_THEMES = {
    "Áries": ("ação", "iniciativa", "coragem"),
    "Touro": ("estabilidade", "valores", "persistência"),
    "Gêmeos": ("aprendizado", "trocas", "movimento mental"),
    "Câncer": ("emoções", "família", "proteção"),
    "Leão": ("expressão", "confiança", "liderança criativa"),
    "Virgem": ("organização", "melhoria contínua", "detalhes"),
    "Libra": ("equilíbrio", "relacionamentos", "justiça"),
    "Escorpião": ("transformação", "profundidade", "intensidade"),
    "Sagitário": ("expansão", "aventura", "sentido"),
    "Capricórnio": ("meta", "disciplina", "construção"),
    "Aquário": ("inovação", "grupo", "futuro"),
    "Peixes": ("imaginação", "empatia", "intuição"),
}

MONTHS_PT = [
    "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
    "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro"
]


def build_report_text_offline(profile: Profile) -> Dict[str, Any]:
    rng = seeded_rng(profile)

    dest_title, *dest_words = DESTINY_THEMES.get(profile.destino, ("Caminho único", "aprendizado", "equilíbrio", "crescimento", "presença"))
    ap_title, *ap_words = PERSONAL_YEAR_THEMES.get(profile.ano_pessoal, ("Movimento do ano", "consciência", "ação", "ajustes", "expansão"))

    sign_words = SIGN_THEMES.get(profile.signo, ("equilíbrio", "presença", "clareza"))
    sign_pack = ", ".join(sign_words)

    disc_pack = DISC_TEXT[profile.disc_primario]
    disc_forcas = ", ".join(disc_pack["forcas"])
    disc_riscos = ", ".join(disc_pack["riscos"])
    disc_style = disc_pack["melhor_estilo"]

    abertura = rng.choice([
        f"Este relatório combina Numerologia (método ND Mais), DISC e Horóscopo para desenhar tendências do seu {profile.ano}.",
        f"Aqui você vê tendências do ano usando três lentes: numerologia, comportamento (DISC) e astrologia.",
        f"Este PDF é um guia prático: forças, riscos e um plano de ação para navegar {profile.ano} com clareza.",
    ])

    resumo = (
        f"<b>Resumo do ano</b><br/>"
        f"<b>Destino {profile.destino}:</b> {dest_title.lower()} — <i>{', '.join(dest_words)}</i>.<br/>"
        f"<b>Ano Pessoal {profile.ano_pessoal}:</b> {ap_title.lower()} — <i>{', '.join(ap_words)}</i>.<br/>"
        f"<b>DISC:</b> predomínio <b>{profile.disc_primario}</b> (forças: {disc_forcas}; atenção: {disc_riscos}).<br/>"
        f"<b>Signo:</b> {profile.signo} (ênfase em {sign_pack}).<br/>"
        f"<br/><b>Tradução prática:</b> escolha poucas metas, sustente o básico e revise o plano toda semana."
    )

    numerologia = (
        f"<b>Número do Destino: {profile.destino} (ND Mais)</b><br/>"
        f"<b>Tema central:</b> {dest_title}.<br/>"
        f"<b>Para aproveitar:</b> use {dest_words[0]} + {dest_words[1]} com {dest_words[2]} como limite saudável.<br/>"
        f"<b>Prática recomendada:</b> 2–3 prioridades + check semanal (feito / em andamento / próximo passo)."
    )

    ano_pessoal_txt = (
        f"<b>Ano Pessoal: {profile.ano_pessoal} ({ap_title})</b><br/>"
        f"<b>Direção:</b> {', '.join(ap_words)}.<br/>"
        f"<b>Funciona bem quando:</b> você mantém constância e ajusta o plano em pequenas melhorias.<br/>"
        f"<b>Cuidado:</b> dispersão e desistir cedo — ritmo vence intensidade."
    )

    disc_txt = (
        f"<b>DISC: predominância {profile.disc_primario}</b><br/>"
        f"<b>Forças:</b> {disc_forcas}.<br/>"
        f"<b>Riscos:</b> {disc_riscos}.<br/>"
        f"<b>Ambiente ideal:</b> {disc_style}.<br/>"
        f"<b>Freio inteligente:</b> antes de decidir, responda: (1) qual é o fato? (2) qual o próximo passo menor? (3) o que é “bom o bastante”?"
    )

    horo_txt = (
        f"<b>Horóscopo: {profile.signo}</b><br/>"
        f"<b>Assinatura:</b> {sign_pack}.<br/>"
        f"<b>Dica:</b> escolha atividades em que essas qualidades virem vantagem (projetos, estudos, relações).<br/>"
        f"<b>Cuidado:</b> exagero do ponto forte pode virar ponto fraco — equilíbrio sempre."
    )

    monthly: List[Tuple[str, str]] = []
    base = reduce_to_1_9(profile.ano_pessoal + profile.destino)
    for i, mes in enumerate(MONTHS_PT, start=1):
        mnum = reduce_to_1_9(base + i)
        tema_m, *w = PERSONAL_YEAR_THEMES.get(mnum, ("Ajustes", "foco", "clareza", "movimento", "equilíbrio"))
        gancho = rng.choice([
            "Priorize o essencial e simplifique.",
            "Converse e alinhe expectativas.",
            "Bom mês para organizar rotina e hábitos.",
            "Comece pequeno e mantenha consistência.",
            "Qualidade primeiro; velocidade depois.",
            "Se houver mudança, trate como oportunidade com cuidado.",
        ])
        monthly.append((mes, f"{tema_m}: {', '.join(w)}. {gancho}"))

    plano = (
        f"<b>Plano de ação</b><br/>"
        f"1) <b>Meta principal:</b> escolha 1 objetivo que mude seu ano (ex.: notas, esporte, idioma, projeto).<br/>"
        f"2) <b>Rotina mínima:</b> 20–40 min por dia (ou 3x/semana) de prática real.<br/>"
        f"3) <b>Check semanal:</b> 10 min: funcionou / travou / próximo passo menor.<br/>"
        f"4) <b>DISC em ação:</b> use seu {profile.disc_primario} para avançar, mas evite o “modo exagero”.<br/>"
        f"5) <b>Energia do signo:</b> procure ambientes que valorizem {sign_pack}."
    )

    riscos = (
        f"<b>Riscos e como neutralizar</b><br/>"
        f"- <b>Distração:</b> limite projetos paralelos e tenha lista “não agora”.<br/>"
        f"- <b>Ansiedade:</b> meça processo (tempo de prática), não só resultado.<br/>"
        f"- <b>Autocrítica:</b> troque “perfeito” por “melhor que semana passada”.<br/>"
        f"- <b>Conflitos:</b> fale cedo, com calma, antes de acumular."
    )

    encerramento = (
        f"<b>Mensagem final</b><br/>"
        f"Seu ano fica melhor quando você escolhe um caminho claro e sustenta o básico. "
        f"Destino {profile.destino} como bússola, Ano Pessoal {profile.ano_pessoal} como ritmo e DISC {profile.disc_primario} como estilo de execução."
    )

    return {
        "abertura": abertura,
        "resumo": resumo,
        "numerologia": numerologia,
        "ano_pessoal": ano_pessoal_txt,
        "disc": disc_txt,
        "horoscopo": horo_txt,
        "mensal": monthly,
        "plano": plano,
        "riscos": riscos,
        "encerramento": encerramento,
    }


# =============================
# IA generativa (OpenAI) opcional
# =============================

def _coerce_monthly(mensal: Any) -> List[Tuple[str, str]]:
    out: List[Tuple[str, str]] = []
    if not isinstance(mensal, list):
        return out
    for item in mensal:
        if isinstance(item, list) and len(item) >= 2:
            out.append((str(item[0]), str(item[1])))
        elif isinstance(item, dict):
            mes = item.get("Mês") or item.get("mes") or item.get("month") or ""
            texto = item.get("texto") or item.get("text") or ""
            if mes and texto:
                out.append((str(mes), str(texto)))
    return out


def _validate_ai_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    required_str = ["abertura", "resumo", "numerologia", "ano_pessoal", "disc", "horoscopo", "plano", "riscos", "encerramento"]
    for k in required_str:
        if k not in payload or not isinstance(payload[k], str) or not payload[k].strip():
            raise ValueError(f"IA retornou JSON inválido: campo '{k}' ausente ou vazio.")

    mensal = _coerce_monthly(payload.get("mensal"))
    if len(mensal) != 12:
        raise ValueError("IA retornou JSON inválido: 'mensal' precisa ter 12 itens (Janeiro–Dezembro).")

    payload["mensal"] = mensal
    return payload


def generate_report_with_openai(profile: Profile, model: str = "gpt-5") -> Dict[str, Any]:
    try:
        from openai import OpenAI
    except Exception as e:
        raise RuntimeError("Pacote 'openai' não encontrado. Instale com: pip install openai") from e

    if not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError("OPENAI_API_KEY não está definido no ambiente. Defina antes de rodar com --ia on.")

    client = OpenAI()

    prompt = f"""
Escreva um relatório anual completo e motivador (sem promessas absolutas), em PT-BR, tom claro e prático.
Evite determinismo: use “tendência”, “possibilidade”, “melhor se”, “vale observar”.
Conteúdo apropriado para adolescentes.

Dados:
- Nome: {profile.nome}
- Nascimento: {profile.nascimento.strftime('%d/%m/%Y')}
- Signo: {profile.signo}
- Número do Destino (ND Mais): {profile.destino}
- Ano alvo: {profile.ano}
- Ano pessoal: {profile.ano_pessoal}
- DISC: D={profile.disc_scores['D']} I={profile.disc_scores['I']} S={profile.disc_scores['S']} C={profile.disc_scores['C']} (predomínio {profile.disc_primario})

RETORNE APENAS um JSON com estas chaves:
- abertura (string)
- resumo (string com HTML simples: <b>, <br/>, <i>)
- numerologia (string HTML simples)
- ano_pessoal (string HTML simples)
- disc (string HTML simples)
- horoscopo (string HTML simples)
- mensal (lista de 12 itens, cada item: ["Mês", "texto"] em PT-BR de Janeiro a Dezembro)
- plano (string HTML simples)
- riscos (string HTML simples)
- encerramento (string HTML simples)

Regras:
- Não use Markdown.
- Não inclua nada fora do JSON.
"""

    resp = client.responses.create(
        model=model,
        input=prompt,
        response_format={"type": "json_object"},
    )

    text: Optional[str] = getattr(resp, "output_text", None)
    if not text:
        # fallback comum
        try:
            text = resp.output[0].content[0].text  # type: ignore[attr-defined]
        except Exception:
            text = str(resp)

    payload = json.loads(text)
    return _validate_ai_payload(payload)


# =============================
# PDF premium + gráfico DISC
# =============================

def sanitize_filename(name: str) -> str:
    name = re.sub(r"[^\w\s-]", "", name, flags=re.UNICODE).strip()
    name = re.sub(r"\s+", "_", name)
    return name[:80] if name else "Pessoa"


def add_page_number(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 9)
    canvas.setFillColor(colors.HexColor("#6b7280"))
    canvas.drawRightString(A4[0] - 2 * cm, 1.2 * cm, f"Página {doc.page}")
    canvas.restoreState()


def make_disc_chart(scores: Dict[str, int], width: float = 16*cm, height: float = 7*cm) -> Drawing:
    d = Drawing(width, height)

    # Fundo “card”
    d.add(Rect(0, 0, width, height, strokeColor=colors.HexColor("#e5e7eb"), fillColor=colors.HexColor("#f9fafb"), strokeWidth=1))

    d.add(String(12, height - 18, "Gráfico DISC (intensidade)", fontName="Helvetica-Bold", fontSize=11, fillColor=colors.HexColor("#111827")))

    chart = VerticalBarChart()
    chart.x = 30
    chart.y = 20
    chart.height = height - 55
    chart.width = width - 60

    vals = [scores.get("D", 0), scores.get("I", 0), scores.get("S", 0), scores.get("C", 0)]
    chart.data = [vals]
    chart.categoryAxis.categoryNames = ["D", "I", "S", "C"]
    chart.valueAxis.valueMin = 0
    chart.valueAxis.valueMax = max(10, max(vals) + 1)
    chart.valueAxis.valueStep = 1

    chart.barWidth = 12
    chart.groupSpacing = 12
    chart.barSpacing = 6

    # Sem cores “custom” (mantém padrão do ReportLab)
    chart.strokeColor = colors.HexColor("#9ca3af")
    chart.valueAxis.strokeColor = colors.HexColor("#9ca3af")
    chart.categoryAxis.strokeColor = colors.HexColor("#9ca3af")
    chart.valueAxis.labels.fillColor = colors.HexColor("#374151")
    chart.categoryAxis.labels.fillColor = colors.HexColor("#374151")

    d.add(chart)

    leg = Legend()
    leg.x = width - 130
    leg.y = height - 40
    leg.fontName = "Helvetica"
    leg.fontSize = 9
    leg.alignment = "right"
    leg.colorNamePairs = [(colors.black, "Pontuação")]
    d.add(leg)

    return d


def cover_block(profile: Profile) -> Drawing:
    w, h = A4
    d = Drawing(w, h)

    # Fundo claro + faixa superior
    d.add(Rect(0, 0, w, h, strokeColor=None, fillColor=colors.HexColor("#ffffff")))
    d.add(Rect(0, h - 140, w, 140, strokeColor=None, fillColor=colors.HexColor("#111827")))

    d.add(String(2.2*cm, h - 70, f"RELATÓRIO DO ANO {profile.ano}", fontName="Helvetica-Bold", fontSize=22, fillColor=colors.white))
    d.add(String(2.2*cm, h - 100, f"{profile.nome}", fontName="Helvetica", fontSize=14, fillColor=colors.HexColor("#e5e7eb")))

    # “Cards” de dados
    card_w = w - 4.4*cm
    card_h = 120
    x = 2.2*cm
    y = h - 300

    d.add(Rect(x, y, card_w, card_h, strokeColor=colors.HexColor("#e5e7eb"), fillColor=colors.HexColor("#f9fafb"), strokeWidth=1))
    d.add(String(x + 14, y + 92, "Dados principais", fontName="Helvetica-Bold", fontSize=12, fillColor=colors.HexColor("#111827")))
    d.add(String(x + 14, y + 70, f"Nascimento: {profile.nascimento.strftime('%d/%m/%Y')}  |  Signo: {profile.signo}", fontName="Helvetica", fontSize=10, fillColor=colors.HexColor("#374151")))
    d.add(String(x + 14, y + 52, f"Nº do Destino (ND Mais): {profile.destino}  |  Ano Pessoal: {profile.ano_pessoal}", fontName="Helvetica", fontSize=10, fillColor=colors.HexColor("#374151")))
    d.add(String(x + 14, y + 34, f"DISC: D={profile.disc_scores['D']} I={profile.disc_scores['I']} S={profile.disc_scores['S']} C={profile.disc_scores['C']}  |  Predomínio: {profile.disc_primario}", fontName="Helvetica", fontSize=10, fillColor=colors.HexColor("#374151")))

    d.add(String(x, 60, "Aviso: leitura simbólica e prática (tendências), não é garantia de eventos.", fontName="Helvetica-Oblique", fontSize=9, fillColor=colors.HexColor("#6b7280")))
    return d


def build_pdf_bytes(profile: Profile, content: Dict[str, Any]) -> bytes:
    styles = getSampleStyleSheet()

    # Estilos “premium”
    title = ParagraphStyle(
        "TitleCustom",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=18,
        leading=22,
        spaceAfter=8,
        textColor=colors.HexColor("#111827"),
    )
    h2 = ParagraphStyle(
        "H2",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=13,
        leading=16,
        spaceBefore=10,
        spaceAfter=6,
        textColor=colors.HexColor("#111827"),
    )
    body = ParagraphStyle(
        "Body",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=10.5,
        leading=14,
        textColor=colors.HexColor("#111827"),
    )
    small = ParagraphStyle(
        "Small",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=9.5,
        leading=12,
        textColor=colors.HexColor("#374151"),
    )
    badge = ParagraphStyle(
        "Badge",
        parent=styles["BodyText"],
        fontName="Helvetica-Bold",
        fontSize=9.5,
        leading=12,
        textColor=colors.white,
    )

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=2.2 * cm,
        rightMargin=2.2 * cm,
        topMargin=2.0 * cm,
        bottomMargin=2.0 * cm,
        title=f"Relatório do Ano - {profile.nome} ({profile.ano})",
        author="Relatório IA",
    )

    story: List[Any] = []

    # Capa premium como desenho (1ª página)
    story.append(Spacer(1, 0))
    story.append(KeepTogether([Paragraph("", body)]))  # âncora
    story.append(PageBreak())

    # Sumário simples
    story.append(Paragraph("Sumário", title))
    sum_rows = [
        ["Seção", "Conteúdo"],
        ["Resumo", "Visão geral do ano e prioridades"],
        ["Numerologia", "Destino + Ano Pessoal (tendências)"],
        ["DISC", "Forças, riscos e estilo de execução"],
        ["Horóscopo", "Assinatura do signo e equilíbrio"],
        ["Previsão mensal", "Janeiro a Dezembro"],
        ["Plano de ação", "Rotina mínima + check semanal"],
    ]
    sum_table = Table(sum_rows, colWidths=[5.2 * cm, 10.3 * cm])
    sum_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#111827")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 10),
        ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#D1D5DB")),
        ("FONTSIZE", (0, 1), (-1, -1), 9.5),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.HexColor("#f9fafb"), colors.whitesmoke]),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(sum_table)
    story.append(Spacer(1, 10))
    story.append(Paragraph(str(content["abertura"]), small))
    story.append(PageBreak())

    # Resumo (com “badge”)
    story.append(Paragraph("Resumo", h2))
    story.append(Paragraph(str(content["resumo"]), body))
    story.append(Spacer(1, 10))

    # Numerologia
    story.append(Paragraph("Numerologia", h2))
    story.append(Paragraph(str(content["numerologia"]), body))
    story.append(Spacer(1, 8))
    story.append(Paragraph(str(content["ano_pessoal"]), body))
    story.append(PageBreak())

    # DISC + gráfico
    story.append(Paragraph("Perfil Comportamental (DISC)", h2))
    story.append(Paragraph(str(content["disc"]), body))
    story.append(Spacer(1, 10))
    disc_chart = make_disc_chart(profile.disc_scores)
    story.append(disc_chart)
    story.append(PageBreak())

    # Horóscopo
    story.append(Paragraph("Horóscopo", h2))
    story.append(Paragraph(str(content["horoscopo"]), body))
    story.append(PageBreak())

    # Previsão mensal
    story.append(Paragraph("Previsão Mensal", h2))
    monthly_rows = [["Mês", "Tendência / foco do mês"]]
    for mes, texto in content["mensal"]:
        monthly_rows.append([mes, texto])

    table = Table(monthly_rows, colWidths=[4.0 * cm, 11.5 * cm])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#111827")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 10),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#D1D5DB")),
        ("FONTSIZE", (0, 1), (-1, -1), 9.5),
        ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.HexColor("#f9fafb"), colors.whitesmoke]),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(table)
    story.append(PageBreak())

    # Plano / riscos / encerramento
    story.append(Paragraph("Plano de Ação", h2))
    story.append(Paragraph(str(content["plano"]), body))
    story.append(Spacer(1, 10))
    story.append(Paragraph("Riscos e Oportunidades", h2))
    story.append(Paragraph(str(content["riscos"]), body))
    story.append(Spacer(1, 12))
    story.append(Paragraph(str(content["encerramento"]), body))

    # Build com capa desenhada manualmente no canvas da 1ª página
    def on_first_page(canvas, doc_):
        renderPDF.draw(cover_block(profile), canvas, 0, 0)
        add_page_number(canvas, doc_)

    def on_later_pages(canvas, doc_):
        add_page_number(canvas, doc_)

    doc.build(story, onFirstPage=on_first_page, onLaterPages=on_later_pages)
    return buf.getvalue()


def build_pdf_file(profile: Profile, content: Dict[str, Any], out_path: str) -> None:
    pdf_bytes = build_pdf_bytes(profile, content)
    with open(out_path, "wb") as f:
        f.write(pdf_bytes)


# =============================
# Orquestração (IA ou Offline com fallback)
# =============================

def generate_content(profile: Profile, use_ia: bool, model: str) -> Dict[str, Any]:
    if use_ia:
        try:
            return generate_report_with_openai(profile, model=model)
        except Exception as e:
            print(f"[AVISO] Falha ao gerar com IA ({e}). Usando modo offline.")
            return build_report_text_offline(profile)
    return build_report_text_offline(profile)


# =============================
# CLI
# =============================

def cli_main():
    parser = argparse.ArgumentParser(description="Relatório do Ano em PDF (ND Mais + DISC + Horóscopo) com capa premium, gráfico DISC e opção IA.")
    parser.add_argument("--nome", required=True, help="Nome da pessoa")
    parser.add_argument("--nascimento", required=True, help="Data de nascimento YYYY-MM-DD")
    parser.add_argument("--ano", required=True, type=int, help="Ano alvo (ex.: 2026)")
    parser.add_argument("--disc", nargs="*", default=["D=0", "I=0", "S=0", "C=0"], help="DISC no formato D=6 I=4 S=7 C=3")
    parser.add_argument("--saida", default="", help="Caminho do PDF (opcional)")
    parser.add_argument("--ia", choices=["on", "off"], default="off", help="Usar IA generativa (OpenAI) para redigir")
    parser.add_argument("--modelo", default="gpt-5", help="Modelo OpenAI (ex.: gpt-5)")

    args = parser.parse_args()

    nascimento = parse_date_iso(args.nascimento)
    profile = Profile(
        nome=args.nome,
        nascimento=nascimento,
        destino=destiny_number_ndmais(nascimento),
        ano=args.ano,
        ano_pessoal=personal_year(nascimento, args.ano),
        signo=zodiac_sign(nascimento),
        disc_scores=parse_disc_scores(args.disc),
        disc_primario="X",  # ajusta abaixo
    )
    profile.disc_primario = disc_primary(profile.disc_scores)

    out_path = args.saida.strip() or f"Relatorio_Ano_{sanitize_filename(profile.nome)}_{profile.ano}.pdf"
    content = generate_content(profile, use_ia=(args.ia == "on"), model=args.modelo)
    build_pdf_file(profile, content, out_path)
    print(f"PDF gerado com sucesso: {out_path}")


# =============================
# FASTAPI (API)
# =============================

app = FastAPI(title="Relatório do Ano (PDF) - ND Mais + DISC + Horóscopo", version="1.0.0")


class DiscModel(BaseModel):
    D: int = Field(0, ge=0, le=100)
    I: int = Field(0, ge=0, le=100)
    S: int = Field(0, ge=0, le=100)
    C: int = Field(0, ge=0, le=100)


class ReportRequest(BaseModel):
    nome: str
    nascimento: str  # YYYY-MM-DD
    ano: int
    disc: DiscModel = DiscModel()
    ia: bool = False
    modelo: str = "gpt-5"


@app.post("/relatorio")
def gerar_relatorio(req: ReportRequest):
    nascimento = parse_date_iso(req.nascimento)
    disc_scores = {"D": req.disc.D, "I": req.disc.I, "S": req.disc.S, "C": req.disc.C}
    profile = Profile(
        nome=req.nome,
        nascimento=nascimento,
        destino=destiny_number_ndmais(nascimento),
        ano=req.ano,
        ano_pessoal=personal_year(nascimento, req.ano),
        signo=zodiac_sign(nascimento),
        disc_scores=disc_scores,
        disc_primario=disc_primary(disc_scores),
    )

    content = generate_content(profile, use_ia=req.ia, model=req.modelo)
    pdf_bytes = build_pdf_bytes(profile, content)

    filename = f"Relatorio_Ano_{sanitize_filename(profile.nome)}_{profile.ano}.pdf"
    return StreamingResponse(
        io.BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# Se rodar como script (CLI), executa CLI. Se rodar com uvicorn, usa a app.
if __name__ == "__main__":
    cli_main()
