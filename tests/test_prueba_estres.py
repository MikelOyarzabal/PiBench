"""Prueba de estrés: la espera a que responda la web."""

import requests

from herramientas import prueba_estres


def test_espera_a_que_la_web_responda(monkeypatch):
    intentos = []

    def estado_falso(url):
        intentos.append(url)
        if len(intentos) < 3:
            raise requests.ConnectionError("todavía arrancando")
        return {"benchmark_en_curso": False}

    monkeypatch.setattr(prueba_estres, "estado", estado_falso)
    monkeypatch.setattr(prueba_estres.time, "sleep", lambda s: None)
    assert prueba_estres.esperar_web("http://x", segundos=15)
    assert len(intentos) == 3


def test_se_rinde_si_la_web_no_responde(monkeypatch):
    def sin_web(url):
        raise requests.ConnectionError("no hay nadie")

    monkeypatch.setattr(prueba_estres, "estado", sin_web)
    assert prueba_estres.esperar_web("http://x", segundos=0) is False
