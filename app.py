import logging
import os

from flask import Flask, render_template, jsonify, request, send_from_directory
from flask_cors import CORS

from garcom import analisar_mercado
from forex_motor import analisar_forex

app = Flask(__name__)
CORS(app)

logging.basicConfig(level=logging.INFO)


@app.route("/manifest.json")
def manifest():
    return send_from_directory(app.root_path, "manifest.json")


@app.route("/sw.js")
def service_worker():
    resposta = send_from_directory(app.root_path, "sw.js")
    resposta.headers["Service-Worker-Allowed"] = "/"
    return resposta


@app.route("/")
def inicio():
    return render_template("index.html")


@app.route("/health")
def health():
    return jsonify({
        "aplicativo": "WANDER ROBOT 2.0",
        "status": "ONLINE",
        "modo": "DEMO",
        "execucao_automatica": False
    })


@app.route("/analisar")
def analisar():
    try:
        estrategia = request.args.get("estrategia", "WANDER")
        corretora = request.args.get("corretora", "BINANCE")
        mercado = request.args.get("mercado", "SPOT")

        resultado = analisar_mercado(
            estrategia=estrategia,
            corretora=corretora,
            mercado=mercado
        )

        return jsonify(resultado)

    except Exception:
        app.logger.exception("Erro na análise")

        return jsonify({
            "status": "ERRO",
            "ativo": "---",
            "sinal": "AGUARDAR",
            "tendencia": "INDEFINIDA",
            "alerta": "Não foi possível validar os dados do mercado."
        }), 503


@app.route("/analisar_forex")
def analisar_forex_rota():
    try:
        modo = request.args.get("modo", "todos")
        simbolo = request.args.get("simbolo", "EUR/USD")
        intervalo = request.args.get("intervalo", "5min")
        estrategia = request.args.get("estrategia", "WANDER")

        resultado = analisar_forex(
            modo=modo,
            simbolo=simbolo,
            intervalo=intervalo,
            estrategia=estrategia
        )

        codigo = 200 if resultado.get("status") == "OK" else 503

        return jsonify(resultado), codigo

    except ValueError as erro:
        return jsonify({
            "status": "ERRO",
            "sinal": "AGUARDAR",
            "alerta": str(erro)
        }), 400

    except Exception:
        app.logger.exception("Erro na análise Forex")

        return jsonify({
            "status": "ERRO",
            "sinal": "AGUARDAR",
            "alerta": "Não foi possível validar os dados Forex."
        }), 503


if __name__ == "__main__":
    porta = int(os.environ.get("PORT", 5000))

    app.run(
        host="0.0.0.0",
        port=porta,
        debug=False
    )
