import logging
import os
from datetime import datetime, timezone, timedelta

import requests

from modulos_vip import executar_modulos_vip

logger = logging.getLogger("WANDER_ROBOT_FOREX")

API_URL = "https://api.twelvedata.com/time_series"
GEMINI_URL = (
    "https://generativelanguage.googleapis.com/v1beta/"
    "models/gemini-3.5-flash-lite:generateContent"
)
FUSO_BRT = timezone(timedelta(hours=-3), "America/Sao_Paulo")

ATIVOS_FOREX = {
    "EUR/USD": "EUR/USD",
    "GBP/JPY": "GBP/JPY",
    "GBP/USD": "GBP/USD",
    "USD/JPY": "USD/JPY",
    "AUD/USD": "AUD/USD",
    "NZD/USD": "NZD/USD",
    "USD/CHF": "USD/CHF",
    "USD/BRL": "USD/BRL",
}

INTERVALOS = {
    "1min": 1,
    "5min": 5,
    "15min": 15,
}


def calcular_ema(valores, periodo):
    if len(valores) < periodo:
        return None

    resultado = sum(valores[:periodo]) / periodo
    fator = 2 / (periodo + 1)

    for valor in valores[periodo:]:
        resultado = (valor - resultado) * fator + resultado

    return resultado


def calcular_rsi(valores, periodo=14):
    if len(valores) <= periodo:
        return None

    variacoes = [
        valores[i] - valores[i - 1]
        for i in range(1, len(valores))
    ]

    ganhos = [max(v, 0) for v in variacoes]
    perdas = [max(-v, 0) for v in variacoes]

    ganho_medio = sum(ganhos[:periodo]) / periodo
    perda_media = sum(perdas[:periodo]) / periodo

    for i in range(periodo, len(ganhos)):
        ganho_medio = (
            ganho_medio * (periodo - 1) + ganhos[i]
        ) / periodo

        perda_media = (
            perda_media * (periodo - 1) + perdas[i]
        ) / periodo

    if ganho_medio == 0 and perda_media == 0:
        return 50.0

    if perda_media == 0:
        return 100.0

    rs = ganho_medio / perda_media
    return 100 - (100 / (1 + rs))


def calcular_macd(valores):
    if len(valores) < 35:
        return None

    ema12 = calcular_ema(valores, 12)
    ema26 = calcular_ema(valores, 26)

    if ema12 is None or ema26 is None:
        return None

    return ema12 - ema26


def calcular_adx(candles, periodo=14):
    if len(candles) < periodo * 2 + 1:
        return None

    movimentos_positivos = []
    movimentos_negativos = []
    ranges = []

    for i in range(1, len(candles)):
        atual = candles[i]
        anterior = candles[i - 1]

        movimento_alta = atual["maxima"] - anterior["maxima"]
        movimento_baixa = anterior["minima"] - atual["minima"]

        dm_positivo = (
            movimento_alta
            if movimento_alta > movimento_baixa and movimento_alta > 0
            else 0
        )

        dm_negativo = (
            movimento_baixa
            if movimento_baixa > movimento_alta and movimento_baixa > 0
            else 0
        )

        tr = max(
            atual["maxima"] - atual["minima"],
            abs(atual["maxima"] - anterior["fechamento"]),
            abs(atual["minima"] - anterior["fechamento"])
        )

        movimentos_positivos.append(dm_positivo)
        movimentos_negativos.append(dm_negativo)
        ranges.append(tr)

    tr_medio = sum(ranges[:periodo]) / periodo
    positivo_medio = sum(movimentos_positivos[:periodo]) / periodo
    negativo_medio = sum(movimentos_negativos[:periodo]) / periodo

    dx_values = []

    for i in range(periodo, len(ranges)):
        if i > periodo:
            tr_medio = (
                tr_medio * (periodo - 1) + ranges[i]
            ) / periodo

            positivo_medio = (
                positivo_medio * (periodo - 1)
                + movimentos_positivos[i]
            ) / periodo

            negativo_medio = (
                negativo_medio * (periodo - 1)
                + movimentos_negativos[i]
            ) / periodo

        if tr_medio == 0:
            dx_values.append(0)
            continue

        di_positivo = 100 * positivo_medio / tr_medio
        di_negativo = 100 * negativo_medio / tr_medio

        soma = di_positivo + di_negativo

        dx = (
            0 if soma == 0
            else 100 * abs(di_positivo - di_negativo) / soma
        )

        dx_values.append(dx)

    if len(dx_values) < periodo:
        return None

    adx = sum(dx_values[:periodo]) / periodo

    for valor in dx_values[periodo:]:
        adx = (adx * (periodo - 1) + valor) / periodo

    return adx


def calcular_atr_series(candles, periodo=14):
    """Retorna a série ATR de Wilder calculada somente com candles fechados."""
    if len(candles) < periodo + 1:
        return []

    ranges = []
    for i in range(1, len(candles)):
        atual = candles[i]
        anterior = candles[i - 1]
        tr = max(
            atual["maxima"] - atual["minima"],
            abs(atual["maxima"] - anterior["fechamento"]),
            abs(atual["minima"] - anterior["fechamento"])
        )
        ranges.append(tr)

    if len(ranges) < periodo:
        return []

    atr = sum(ranges[:periodo]) / periodo
    valores = [atr]
    for valor in ranges[periodo:]:
        atr = ((atr * (periodo - 1)) + valor) / periodo
        valores.append(atr)
    return valores


def calcular_volatilidade(candles, preco):
    atrs = calcular_atr_series(candles, 14)
    if not atrs or preco <= 0:
        return {
            "atr": None,
            "volatilidade_pct": None,
            "volatilidade_indice": None,
            "volatilidade_classificacao": "INDEFINIDA"
        }

    atr_atual = atrs[-1]
    base = sorted(atrs[-20:])
    meio = len(base) // 2
    mediana = (base[meio] if len(base) % 2 else
               (base[meio - 1] + base[meio]) / 2)
    indice = (atr_atual / mediana * 100) if mediana > 0 else 100.0

    if indice < 80:
        classificacao = "BAIXA"
    elif indice > 120:
        classificacao = "ALTA"
    else:
        classificacao = "MODERADA"

    return {
        "atr": round(atr_atual, 6),
        "volatilidade_pct": round((atr_atual / preco) * 100, 4),
        "volatilidade_indice": round(indice, 1),
        "volatilidade_classificacao": classificacao
    }


def calcular_indice_confluencia(sinal, tendencia, preco, ema9, ema21, ema50, rsi, macd, adx):
    """Pontuação heurística de alinhamento técnico; não é probabilidade de acerto."""
    if sinal not in ("COMPRA", "VENDA", "AGUARDAR"):
        raise ValueError("Sinal inválido para cálculo de confluência técnica.")

    def pontuar_direcao(direcao):
        pontos = 0
        if direcao == "COMPRA":
            if tendencia == "ALTA":
                pontos += 25
            if preco > ema9:
                pontos += 15
            if 40 <= rsi <= 65:
                pontos += 15
            elif 35 <= rsi < 40 or 65 < rsi <= 70:
                pontos += 7
            if macd > 0:
                pontos += 20
        else:
            if tendencia == "BAIXA":
                pontos += 25
            if preco < ema9:
                pontos += 15
            if 35 <= rsi <= 60:
                pontos += 15
            elif 30 <= rsi < 35 or 60 < rsi <= 65:
                pontos += 7
            if macd < 0:
                pontos += 20

        if adx >= 25:
            pontos += 25
        elif adx >= 20:
            pontos += 15
        elif adx >= 15:
            pontos += 8

        return max(0, min(100, int(round(pontos))))

    if sinal == "AGUARDAR":
        # Mostra o lado tecnicamente mais alinhado, sem transformar isso em sinal de entrada.
        return max(pontuar_direcao("COMPRA"), pontuar_direcao("VENDA"))

    return pontuar_direcao(sinal)


def interpretar_com_ia(resultados):
    """Uma chamada Gemini por varredura. A IA comenta, mas nunca muda sinais/cálculos."""
    chave = os.environ.get("GEMINI_API_KEY")
    if not chave:
        return {
            "status": "NAO_CONFIGURADA",
            "resumo": "Chave GEMINI_API_KEY não configurada.",
            "pontos_favoraveis": [],
            "riscos": []
        }

    dados = [{
        "ativo": item.get("ativo"),
        "sinal_tecnico": item.get("sinal"),
        "tendencia": item.get("tendencia"),
        "indice_confluencia": item.get("indice_confluencia"),
        "rsi": item.get("rsi"),
        "macd": item.get("macd"),
        "adx": item.get("adx"),
        "volatilidade_classificacao": item.get("volatilidade_classificacao"),
        "volatilidade_pct": item.get("volatilidade_pct")
    } for item in resultados]

    instrucao = (
        "Você é um assistente de interpretação de indicadores Forex. "
        "Analise apenas os dados fornecidos. Não invente cotações, notícias, "
        "probabilidades ou percentuais. Não recomende executar operações. "
        "Explique concordâncias, divergências e riscos de volatilidade. "
        "O índice de confluência é heurístico, não é chance de lucro. "
        "Responda somente JSON válido com as chaves: resumo (string), "
        "pontos_favoraveis (lista de strings), riscos (lista de strings). "
        "Se não houver sinal, diga isso claramente. Dados: "
        + str(dados)
    )

    try:
        resposta = requests.post(
            GEMINI_URL,
            headers={
                "x-goog-api-key": chave,
                "Content-Type": "application/json"
            },
            json={
                "contents": [{"parts": [{"text": instrucao}]}],
                "generationConfig": {
                    "temperature": 0.2,
                    "maxOutputTokens": 450,
                    "responseMimeType": "application/json"
                }
            },
            timeout=20
        )
        resposta.raise_for_status()
        corpo = resposta.json()
        texto = corpo["candidates"][0]["content"]["parts"][0]["text"]
        import json
        interpretacao = json.loads(texto)
        return {
            "status": "OK",
            "modelo": "gemini-3.5-flash-lite",
            "resumo": str(interpretacao.get("resumo", "Análise recebida."))[:1200],
            "pontos_favoraveis": [str(x)[:300] for x in interpretacao.get("pontos_favoraveis", [])[:5]],
            "riscos": [str(x)[:300] for x in interpretacao.get("riscos", [])[:5]]
        }
    except Exception as erro:
        logger.warning("Interpretação Gemini indisponível: %s", erro)
        return {
            "status": "INDISPONIVEL",
            "resumo": "A análise técnica foi concluída, mas a interpretação por IA não ficou disponível nesta consulta.",
            "pontos_favoraveis": [],
            "riscos": []
        }


def buscar_candles_forex(simbolo, intervalo):
    chave = os.environ.get("TWELVE_DATA_API_KEY")

    if not chave:
        raise ValueError("Chave Twelve Data não configurada no Render.")

    if simbolo not in ATIVOS_FOREX:
        raise ValueError("Par Forex não autorizado.")

    if intervalo not in INTERVALOS:
        raise ValueError("Intervalo inválido.")

    resposta = requests.get(
        API_URL,
        params={
            "symbol": ATIVOS_FOREX[simbolo],
            "interval": intervalo,
            "outputsize": 100,
            "timezone": "UTC",
            "apikey": chave
        },
        timeout=25
    )

    resposta.raise_for_status()
    dados = resposta.json()

    if dados.get("status") == "error" or "values" not in dados:
        mensagem = dados.get(
            "message",
            "A Twelve Data não forneceu cotações."
        )
        raise ValueError(mensagem)

    valores = dados["values"]

    candles = []

    for item in valores:
        candles.append({
            "data": datetime.strptime(
                item["datetime"], "%Y-%m-%d %H:%M:%S"
            ).replace(tzinfo=timezone.utc),
            "abertura": float(item["open"]),
            "maxima": float(item["high"]),
            "minima": float(item["low"]),
            "fechamento": float(item["close"]),
            "volume": float(item.get("volume") or 0)
        })

    candles.sort(key=lambda candle: candle["data"])

    agora = datetime.now(timezone.utc)
    minutos = INTERVALOS[intervalo]

    # Mantém somente candles cujo período já terminou.
    candles = [
        candle for candle in candles
        if candle["data"] + timedelta(minutes=minutos) <= agora
    ]

    if len(candles) < 60:
        raise ValueError("Histórico fechado insuficiente para análise.")

    return candles


def analisar_par_forex(simbolo, intervalo="5min", estrategia="WANDER"):
    estrategia = estrategia.upper().strip()

    if estrategia not in ["WANDER", "ZEUS", "ETARE"]:
        raise ValueError("Estratégia inválida.")

    candles = buscar_candles_forex(simbolo, intervalo)
    try:
        modulos_vip = executar_modulos_vip(candles)
    except Exception as erro:
        logger.warning("Modulos VIP indisponiveis para %s: %s", simbolo, erro)
        modulos_vip = {
            "status": "INDISPONIVEL",
            "versao": None,
            "modulos": {},
            "erro": str(erro),
            "aviso": "A analise Forex principal foi mantida sem os modulos VIP."
        }


    fechamentos = [c["fechamento"] for c in candles]

    ema9 = calcular_ema(fechamentos, 9)
    ema21 = calcular_ema(fechamentos, 21)
    ema50 = calcular_ema(fechamentos, 50)
    rsi = calcular_rsi(fechamentos)
    macd = calcular_macd(fechamentos)
    adx = calcular_adx(candles)

    if any(v is None for v in [ema9, ema21, ema50, rsi, macd, adx]):
        raise ValueError("Não foi possível calcular todos os indicadores.")

    preco = fechamentos[-1]
    abertura = candles[-1]["abertura"]
    preco_anterior = fechamentos[-2]

    if ema9 > ema21 > ema50:
        tendencia = "ALTA"
    elif ema9 < ema21 < ema50:
        tendencia = "BAIXA"
    else:
        tendencia = "LATERAL"

    maximas = [c["maxima"] for c in candles[-21:-1]]
    minimas = [c["minima"] for c in candles[-21:-1]]

    rompimento_alta = (
        preco > max(maximas) and preco > abertura
    )

    rompimento_baixa = (
        preco < min(minimas) and preco < abertura
    )

    if estrategia == "WANDER":
        compra = (
            tendencia == "ALTA"
            and preco > ema9
            and 40 <= rsi <= 65
        )

        venda = (
            tendencia == "BAIXA"
            and preco < ema9
            and 35 <= rsi <= 60
        )

    elif estrategia == "ZEUS":
        compra = rompimento_alta and tendencia == "ALTA"
        venda = rompimento_baixa and tendencia == "BAIXA"

    else:
        compra = (
            rsi <= 35
            and preco > preco_anterior
            and preco > abertura
        )

        venda = (
            rsi >= 65
            and preco < preco_anterior
            and preco < abertura
        )

    if compra and not venda:
        sinal = "COMPRA"
    elif venda and not compra:
        sinal = "VENDA"
    else:
        sinal = "AGUARDAR"

    volatilidade = calcular_volatilidade(candles, preco)
    indice_confluencia = calcular_indice_confluencia(
        sinal, tendencia, preco, ema9, ema21, ema50, rsi, macd, adx
    )
    ultima_cotacao_utc = candles[-1]["data"]
    ultima_cotacao_brt = ultima_cotacao_utc.astimezone(FUSO_BRT)

    return {
        "ativo": simbolo,
        "simbolo": simbolo,
        "sinal": sinal,
        "tendencia": tendencia,
        "preco": preco,
        "ema9": round(ema9, 6),
        "ema21": round(ema21, 6),
        "ema50": round(ema50, 6),
        "rsi": round(rsi, 2),
        "macd": round(macd, 6),
        "adx": round(adx, 2),
        "estrategia": estrategia,
        "intervalo": intervalo,
        "ultima_cotacao": ultima_cotacao_utc.isoformat(),
        "ultima_cotacao_brt": ultima_cotacao_brt.isoformat(),
        "ultima_cotacao_formatada": ultima_cotacao_brt.strftime("%d/%m/%Y %H:%M:%S"),
        "indice_confluencia": indice_confluencia,
        "confianca_tecnica": indice_confluencia,
        "criterio_confianca": "Índice heurístico de confluência técnica; não representa probabilidade de acerto.",
        **volatilidade,
        "modulos_vip": modulos_vip,
        "status": "OK"
    }


def analisar_forex(modo="todos", simbolo="EUR/USD",
                   intervalo="5min", estrategia="WANDER"):

    consulta_utc = datetime.now(timezone.utc)
    consulta_brt = consulta_utc.astimezone(FUSO_BRT)
    modo = modo.lower().strip()

    if modo not in ["todos", "selecionado"]:
        raise ValueError("Modo de escaneamento inválido.")

    if intervalo not in INTERVALOS:
        raise ValueError("Intervalo inválido.")

    if modo == "selecionado":
        if simbolo not in ATIVOS_FOREX:
            raise ValueError("Par Forex não autorizado.")
        ativos = [simbolo]
    else:
        ativos = list(ATIVOS_FOREX.keys())

    resultados = []
    erros = []

    for par in ativos:
        try:
            resultado = analisar_par_forex(
                par,
                intervalo,
                estrategia
            )
            resultados.append(resultado)

        except Exception as erro:
            logger.warning("Falha na análise de %s: %s", par, erro)
            erros.append({
                "ativo": par,
                "erro": str(erro)
            })

    sinais = [
        item for item in resultados
        if item["sinal"] in ["COMPRA", "VENDA"]
    ]

    direcoes = {item["sinal"] for item in sinais}

    if not resultados:
        return {
            "status": "ERRO",
            "modo": modo,
            "sinal": "AGUARDAR",
            "ativo": "---",
            "tendencia": "INDEFINIDA",
            "alerta": "Não foi possível obter cotações Forex.",
            "resultados": [],
            "erros": erros,
            "consulta_em_utc": consulta_utc.isoformat(),
            "consulta_em_brt": consulta_brt.isoformat(),
            "ia_analise": {"status": "NAO_EXECUTADA", "resumo": "Sem dados para interpretação."}
        }

    if len(direcoes) == 1:
        escolhido = sinais[0]
        alerta = "Sinal técnico identificado. Não representa garantia de lucro."
    else:
        escolhido = {
            "ativo": "---",
            "simbolo": "---",
            "sinal": "AGUARDAR",
            "tendencia": "INDEFINIDA",
            "preco": None,
            "ema9": None,
            "ema21": None,
            "rsi": None,
            "macd": None,
            "adx": None
        }

        if len(direcoes) > 1:
            alerta = "Sinais em direções diferentes. Aguardar confirmação."
        else:
            alerta = "Nenhuma entrada confirmada neste momento."

    escolhido = dict(escolhido)

    ia_analise = interpretar_com_ia(resultados)

    escolhido.update({
        "status": "OK",
        "modo": modo,
        "intervalo": intervalo,
        "estrategia": estrategia,
        "alerta": alerta,
        "resultados": resultados,
        "erros": erros,
        "consulta_em_utc": consulta_utc.isoformat(),
        "consulta_em_brt": consulta_brt.isoformat(),
        "consulta_em_brt_formatada": consulta_brt.strftime("%d/%m/%Y %H:%M:%S"),
        "ia_analise": ia_analise
    })

    return escolhido
