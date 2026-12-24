import pytest

from rota_escolar import (
    Ponto,
    carregar,
    custo_caminho,
    dividir_em_viagens,
    dois_opt,
    haversine_km,
    para_geojson,
    para_html,
    planejar_rotas,
    simular_gps,
    vizinho_mais_proximo,
)


def test_haversine_mesmo_ponto_e_zero():
    p = Ponto("a", -7.17, -35.87)
    assert haversine_km(p, p) == 0


def test_haversine_um_grau_de_latitude():
    a, b = Ponto("a", 0, 0), Ponto("b", 1, 0)
    assert haversine_km(a, b) == pytest.approx(111.19, abs=0.1)


def test_dois_opt_nao_piora_e_mantem_extremos():
    garagem, escola, paradas, _ = carregar("paradas_exemplo.json")
    base = [garagem, *vizinho_mais_proximo(garagem, paradas), escola]
    otimo = dois_opt(base)
    assert custo_caminho(otimo) <= custo_caminho(base) + 1e-9
    assert otimo[0] == garagem and otimo[-1] == escola
    assert sorted(p.nome for p in otimo) == sorted(p.nome for p in base)


def test_viagens_respeitam_capacidade_e_visitam_tudo():
    garagem, _, paradas, capacidade = carregar("paradas_exemplo.json")
    viagens = dividir_em_viagens(garagem, paradas, capacidade)
    assert all(sum(p.alunos for p in v) <= capacidade for v in viagens)
    visitadas = [p.nome for v in viagens for p in v]
    assert sorted(visitadas) == sorted(p.nome for p in paradas)


def test_parada_maior_que_capacidade_gera_erro():
    g = Ponto("g", 0, 0)
    with pytest.raises(ValueError):
        dividir_em_viagens(g, [Ponto("x", 0, 0.01, alunos=50)], capacidade=40)


def test_chegadas_sao_crescentes():
    garagem, escola, paradas, capacidade = carregar("paradas_exemplo.json")
    for r in planejar_rotas(garagem, escola, paradas, capacidade):
        assert r.chegadas_min == sorted(r.chegadas_min)
        assert r.duracao_min >= r.chegadas_min[-1]


def test_simulacao_gps_termina_na_escola():
    garagem, escola, paradas, capacidade = carregar("paradas_exemplo.json")
    rota = planejar_rotas(garagem, escola, paradas, capacidade)[0]
    leituras = list(simular_gps(rota))
    assert leituras[0]["lat"] == garagem.lat
    assert leituras[-1]["lat"] == escola.lat
    tempos = [x["t_s"] for x in leituras]
    assert tempos == sorted(tempos)


def test_exportacoes():
    garagem, escola, paradas, capacidade = carregar("paradas_exemplo.json")
    rotas = planejar_rotas(garagem, escola, paradas, capacidade)
    geo = para_geojson(rotas)
    assert geo["type"] == "FeatureCollection"
    assert "leaflet" in para_html(rotas).lower()
