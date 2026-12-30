
"""
VANDERBOT PREMIUM
MODULOS VIP - VERSAO 1.0

Implementacoes tecnicas proprias.
Nao representam os indicadores comerciais originais.
Nao executam ordens e nao garantem resultados.
"""


def _validar_candles(candles, minimo=50):
    if not isinstance(candles, list) or len(candles) < minimo:
        raise ValueError("Historico insuficiente para os modulos VIP.")

    campos = ("abertura", "maxima", "minima", "fechamento")

    for candle in candles:
        if not isinstance(candle, dict):
            raise ValueError("Formato de candle invalido.")

        for campo in campos:
            valor = candle.get(campo)

            if not isinstance(valor, (int, float)):
                raise ValueError("Valor de candle invalido.")

        if candle["maxima"] < candle["minima"]:
            raise ValueError("Maxima menor que minima.")

    return True


def _ema(valores, periodo):
    if len(valores) < periodo:
        return None

    resultado = sum(valores[:periodo]) / periodo
    multiplicador = 2 / (periodo + 1)

    for valor in valores[periodo:]:
        resultado = (
            valor * multiplicador
            + resultado * (1 - multiplicador)
        )

    return resultado


def _calcular_atr(candles, periodo=14):
    if len(candles) < periodo + 1:
        return None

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
        return None

    atr = sum(ranges[:periodo]) / periodo

    for valor in ranges[periodo:]:
        atr = ((atr * (periodo - 1)) + valor) / periodo

    return atr


# ==================================================
# MODULO 1 - VIP MARKET SCANNER
# ==================================================

def modulo_market_scanner(candles):
    _validar_candles(candles)

    fechamentos = [c["fechamento"] for c in candles]

    preco = fechamentos[-1]
    ema9 = _ema(fechamentos, 9)
    ema21 = _ema(fechamentos, 21)
    ema50 = _ema(fechamentos, 50)

    if ema9 > ema21 > ema50:
        tendencia = "ALTA"
    elif ema9 < ema21 < ema50:
        tendencia = "BAIXA"
    else:
        tendencia = "LATERAL"

    atr = _calcular_atr(candles)

    return {
        "status": "OK",
        "nome": "VIP MARKET SCANNER",
        "preco": round(preco, 6),
        "tendencia": tendencia,
        "ema9": round(ema9, 6),
        "ema21": round(ema21, 6),
        "ema50": round(ema50, 6),
        "atr": round(atr, 8) if atr is not None else None
    }


# ==================================================
# MODULO 2 - CLOUD BAND SIGNALS
# ==================================================

def modulo_cloud_bands(candles):
    _validar_candles(candles)

    fechamentos = [c["fechamento"] for c in candles]

    preco = fechamentos[-1]
    media = _ema(fechamentos, 21)
    atr = _calcular_atr(candles)

    if atr is None:
        raise ValueError("ATR insuficiente para as bandas.")

    superior = media + (atr * 1.5)
    inferior = media - (atr * 1.5)

    if preco > superior:
        posicao = "ACIMA_DAS_BANDAS"
    elif preco < inferior:
        posicao = "ABAIXO_DAS_BANDAS"
    else:
        posicao = "DENTRO_DAS_BANDAS"

    return {
        "status": "OK",
        "nome": "CLOUD BAND SIGNALS",
        "banda_superior": round(superior, 6),
        "banda_central": round(media, 6),
        "banda_inferior": round(inferior, 6),
        "posicao_preco": posicao,
        "atr_utilizado": round(atr, 8)
    }


# ==================================================
# MODULO 3 - MARKET PREDICTION
# ==================================================

def modulo_market_prediction(candles):
    _validar_candles(candles)

    fechamentos = [c["fechamento"] for c in candles]

    preco = fechamentos[-1]
    ema9 = _ema(fechamentos, 9)
    ema21 = _ema(fechamentos, 21)

    variacao = preco - fechamentos[-6]

    if ema9 > ema21 and variacao > 0:
        cenario = "CONTINUACAO_DE_ALTA"

    elif ema9 < ema21 and variacao < 0:
        cenario = "CONTINUACAO_DE_BAIXA"

    elif ema9 > ema21 and variacao <= 0:
        cenario = "POSSIVEL_PERDA_DE_FORCA"

    elif ema9 < ema21 and variacao >= 0:
        cenario = "POSSIVEL_RECUPERACAO"

    else:
        cenario = "MERCADO_LATERAL"

    return {
        "status": "OK",
        "nome": "MARKET PREDICTION",
        "cenario": cenario,
        "variacao_recente": round(variacao, 6),
        "tipo": "CENARIO_TECNICO_NAO_PROBABILISTICO"
    }


# ==================================================
# MODULO 4 - TREND NAVIGATOR
# ==================================================

def modulo_trend_navigator(candles):
    _validar_candles(candles)

    fechamentos = [c["fechamento"] for c in candles]

    ema9 = _ema(fechamentos, 9)
    ema21 = _ema(fechamentos, 21)
    ema50 = _ema(fechamentos, 50)

    if ema9 > ema21 > ema50:
        direcao = "ALTA"
        alinhamento = "COMPLETO"

    elif ema9 < ema21 < ema50:
        direcao = "BAIXA"
        alinhamento = "COMPLETO"

    else:
        direcao = "LATERAL"
        alinhamento = "DIVERGENTE"

    return {
        "status": "OK",
        "nome": "TREND NAVIGATOR",
        "direcao": direcao,
        "alinhamento": alinhamento,
        "ema9": round(ema9, 6),
        "ema21": round(ema21, 6),
        "ema50": round(ema50, 6),
        "periodos_comparados": ["9", "21", "50"],
        "observacao": "Comparacao de medias no mesmo intervalo."
    }


# ==================================================
# MODULO 5 - VIP OSCILLATOR
# ==================================================

def modulo_vip_oscillator(candles, periodo=14):
    _validar_candles(candles, periodo + 2)

    fechamentos = [c["fechamento"] for c in candles]

    ganhos = []
    perdas = []

    for i in range(1, len(fechamentos)):
        diferenca = fechamentos[i] - fechamentos[i - 1]

        ganhos.append(max(diferenca, 0))
        perdas.append(max(-diferenca, 0))

    media_ganhos = sum(ganhos[-periodo:]) / periodo
    media_perdas = sum(perdas[-periodo:]) / periodo

    if media_perdas == 0:
        rsi = 100.0 if media_ganhos > 0 else 50.0
    else:
        rs = media_ganhos / media_perdas
        rsi = 100 - (100 / (1 + rs))

    if rsi >= 70:
        leitura = "SOBRECOMPRA"
    elif rsi <= 30:
        leitura = "SOBREVENDA"
    else:
        leitura = "NEUTRO"

    return {
        "status": "OK",
        "nome": "VIP OSCILLATOR",
        "valor": round(rsi, 2),
        "leitura": leitura,
        "periodo": periodo
    }


# ==================================================
# MODULO 6 - SUPPORT/RESISTANCE MATRIX
# ==================================================

def modulo_support_resistance(candles, periodo=20):
    _validar_candles(candles, periodo + 1)

    historico = candles[-(periodo + 1):-1]

    suporte = min(c["minima"] for c in historico)
    resistencia = max(c["maxima"] for c in historico)

    preco = candles[-1]["fechamento"]

    if preco <= suporte:
        posicao = "PROXIMO_DO_SUPORTE"

    elif preco >= resistencia:
        posicao = "PROXIMO_DA_RESISTENCIA"

    else:
        posicao = "ENTRE_AS_ZONAS"

    return {
        "status": "OK",
        "nome": "SUPPORT_RESISTANCE_MATRIX",
        "suporte": round(suporte, 6),
        "resistencia": round(resistencia, 6),
        "preco": round(preco, 6),
        "posicao": posicao,
        "periodo": periodo
    }


# ==================================================
# EXECUCAO DOS SEIS MODULOS
# ==================================================

def executar_modulos_vip(candles):
    _validar_candles(candles)

    return {
        "status": "OK",
        "versao": "1.0",
        "modulos": {
            "market_scanner": modulo_market_scanner(candles),
            "cloud_bands": modulo_cloud_bands(candles),
            "market_prediction": modulo_market_prediction(candles),
            "trend_navigator": modulo_trend_navigator(candles),
            "vip_oscillator": modulo_vip_oscillator(candles),
            "support_resistance": modulo_support_resistance(candles)
        },
        "aviso": (
            "Indicadores tecnicos experimentais. "
            "Nao representam probabilidade de acerto "
            "nem garantia de resultado."
        )
    }
