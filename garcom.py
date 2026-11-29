
import os
import json
from datetime import datetime, timezone, timedelta
from urllib.parse import urlencode
from urllib.request import urlopen
from urllib.error import URLError, HTTPError


ATIVOS = ["EUR/USD", "GBP/USD", "USD/JPY"]
INTERVALO = 5
LIMITE_CANDLES = 100


def buscar_candles(ativo):
    chave = os.getenv("TWELVE_DATA_API_KEY")

    if not chave:
        raise Exception("Chave TWELVE_DATA_API_KEY não configurada no Render.")

    parametros = {
        "symbol": ativo,
        "interval": "5min",
        "outputsize": LIMITE_CANDLES,
        "timezone": "UTC",
        "apikey": chave
    }

    url = "https://api.twelvedata.com/time_series?" + urlencode(parametros)

    try:
        with urlopen(url, timeout=15) as resposta:
            dados = json.loads(resposta.read().decode("utf-8"))
    except (URLError, HTTPError, TimeoutError):
        raise Exception("Não foi possível consultar o Twelve Data.")

    if "values" not in dados:
        mensagem = dados.get("message", "Resposta inválida do Twelve Data.")
        raise Exception(mensagem)

    candles = []

    for item in reversed(dados["values"]):
        candles.append({
            "data": datetime.strptime(
                item["datetime"], "%Y-%m-%d %H:%M:%S"
            ).replace(tzinfo=timezone.utc),
            "open": float(item["open"]),
            "high": float(item["high"]),
            "low": float(item["low"]),
            "close": float(item["close"])
        })

    if len(candles) < 60:
        raise Exception("Histórico insuficiente para análise.")

    agora = datetime.now(timezone.utc)

    # Retira a vela que ainda está em formação.
    if candles[-1]["data"] + timedelta(minutes=5) > agora:
        candles.pop()

    if not candles:
        raise Exception("Não há velas fechadas disponíveis.")

    # Não utiliza cotações antigas.
    idade = agora - candles[-1]["data"]

    if idade > timedelta(minutes=15):
        raise Exception("Cotação antiga ou mercado fechado.")

    return candles


def calcular_ema(valores, periodo):
    fator = 2 / (periodo + 1)
    ema = valores[0]

    for valor in valores[1:]:
        ema = (valor * fator) + (ema * (1 - fator))

    return ema


def calcular_rsi(valores, periodo=14):
    ganhos = []
    perdas = []

    for i in range(len(valores) - periodo, len(valores)):
        diferenca = valores[i] - valores[i - 1]

        ganhos.append(max(diferenca, 0))
        perdas.append(max(-diferenca, 0))

    media_ganho = sum(ganhos) / periodo
    media_perda = sum(perdas) / periodo

    if media_perda == 0:
        return 100.0

    rs = media_ganho / media_perda
    return 100 - (100 / (1 + rs))


def analisar_estrategia(candles, estrategia):
    fechamentos = [c["close"] for c in candles]

    ema9 = calcular_ema(fechamentos, 9)
    ema21 = calcular_ema(fechamentos, 21)
    ema50 = calcular_ema(fechamentos, 50)
    rsi = calcular_rsi(fechamentos)

    atual = candles[-1]
    anterior = candles[-2]

    alta = ema9 > ema21 > ema50
    baixa = ema9 < ema21 < ema50

    if alta:
        tendencia = "ALTA"
    elif baixa:
        tendencia = "BAIXA"
    else:
        tendencia = "LATERAL"

    compra = False
    venda = False

    if estrategia == "WANDER":
        compra = (
            alta
            and 50 < rsi < 68
            and atual["close"] > atual["open"]
        )

        venda = (
            baixa
            and 32 < rsi < 50
            and atual["close"] < atual["open"]
        )

    elif estrategia == "ZEUS":
        ultimas = candles[-21:-1]

        maior_maxima = max(c["high"] for c in ultimas)
        menor_minima = min(c["low"] for c in ultimas)

        compra = (
            atual["close"] > maior_maxima
            and atual["close"] > atual["open"]
        )

        venda = (
            atual["close"] < menor_minima
            and atual["close"] < atual["open"]
        )

    elif estrategia == "ETARE":
        compra = (
            rsi <= 30
            and atual["close"] > atual["open"]
            and atual["close"] > anterior["close"]
        )

        venda = (
            rsi >= 70
            and atual["close"] < atual["open"]
            and atual["close"] < anterior["close"]
        )

    if compra:
        sinal = "COMPRA (CALL) 🟢"
        alerta = "Condição técnica de compra identificada."
    elif venda:
        sinal = "VENDA (PUT) 🔴"
        alerta = "Condição técnica de venda identificada."
    else:
        sinal = "AGUARDAR"
        alerta = "Sem condição de entrada confirmada."

    return {
        "sinal": sinal,
        "tendencia": tendencia,
        "alerta": alerta,
        "preco": atual["close"],
        "rsi": round(rsi, 2)
    }


def analisar_mercado(estrategia, id_user):
    estrategia = str(estrategia).upper().strip()

    estrategias_validas = ["WANDER", "ZEUS", "ETARE"]

    if estrategia not in estrategias_validas:
        return {
            "ativo": "ERRO",
            "sinal": "ESTRATÉGIA INVÁLIDA",
            "assertividade": "NÃO CALCULADA",
            "alerta": "Selecione uma estratégia válida.",
            "tendencia": "---"
        }

    if not os.getenv("TWELVE_DATA_API_KEY"):
        return {
            "ativo": "EUR/USD",
            "sinal": "AGUARDAR",
            "assertividade": "NÃO CALCULADA",
            "alerta": "Chave Twelve Data não configurada.",
            "tendencia": "INDEFINIDA"
        }

    primeiro_resultado = None
    erros = []

    for ativo in ATIVOS:
        try:
            candles = buscar_candles(ativo)
            resultado = analisar_estrategia(candles, estrategia)

            resposta = {
                "ativo": ativo,
                "sinal": resultado["sinal"],
                "assertividade": "NÃO CALCULADA",
                "alerta": resultado["alerta"],
                "tendencia": resultado["tendencia"],
                "preco": resultado["preco"],
                "rsi": resultado["rsi"]
            }

            if primeiro_resultado is None:
                primeiro_resultado = resposta

            if resultado["sinal"] != "AGUARDAR":
                return resposta

        except Exception as erro:
            erros.append(str(erro))

    if primeiro_resultado is not None:
        return primeiro_resultado

    return {
        "ativo": "FOREX",
        "sinal": "AGUARDAR",
        "assertividade": "NÃO CALCULADA",
        "alerta": erros[0] if erros else "Dados indisponíveis.",
        "tendencia": "INDEFINIDA"
    }
