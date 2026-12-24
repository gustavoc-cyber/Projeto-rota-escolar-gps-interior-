#!/usr/bin/env python3
"""
Rota Escolar GPS - planejamento de rotas para ônibus escolar rural.

O que faz:
  1. Lê garagem, escola e paradas (com nº de alunos) de um arquivo JSON.
  2. Divide as paradas em viagens respeitando a capacidade do ônibus.
  3. Otimiza a ordem das paradas de cada viagem
     (vizinho mais próximo + melhoria 2-opt).
  4. Estima distância, tempo e horário de chegada em cada parada.
  5. Simula o sinal de GPS do ônibus percorrendo a rota.
  6. Exporta GeoJSON e um mapa HTML (Leaflet) para visualizar.

Usa apenas a biblioteca padrão do Python (3.9+).

Uso:
    python rota_escolar.py paradas_exemplo.json --html mapa.html --geojson rota.geojson
    python rota_escolar.py paradas_exemplo.json --simular
"""
from __future__ import annotations

import argparse
import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator

RAIO_TERRA_KM = 6371.0088
# Estrada rural é mais sinuosa que a linha reta: multiplicamos a distância.
FATOR_SINUOSIDADE = 1.3
VELOCIDADE_MEDIA_KMH = 30.0   # estrada de terra / vicinal
TEMPO_PARADA_MIN = 1.0        # parada + abrir/fechar porta
TEMPO_POR_ALUNO_MIN = 0.3     # embarque de cada aluno


# --------------------------------------------------------------------------
# Modelos
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class Ponto:
    nome: str
    lat: float
    lon: float
    alunos: int = 0


@dataclass
class Rota:
    numero: int
    pontos: list[Ponto]                 # garagem -> paradas -> escola
    distancia_km: float = 0.0           # em linha reta entre pontos
    distancia_estrada_km: float = 0.0   # com fator de sinuosidade
    duracao_min: float = 0.0
    alunos: int = 0
    chegadas_min: list[float] = field(default_factory=list)  # minutos desde a saída


# --------------------------------------------------------------------------
# Geografia
# --------------------------------------------------------------------------
def haversine_km(a: Ponto, b: Ponto) -> float:
    """Distância em km entre dois pontos (fórmula de Haversine)."""
    lat1, lon1, lat2, lon2 = map(math.radians, (a.lat, a.lon, b.lat, b.lon))
    h = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    )
    return 2 * RAIO_TERRA_KM * math.asin(math.sqrt(h))


def custo_caminho(caminho: list[Ponto]) -> float:
    return sum(haversine_km(a, b) for a, b in zip(caminho, caminho[1:]))


# --------------------------------------------------------------------------
# Otimização
# --------------------------------------------------------------------------
def vizinho_mais_proximo(inicio: Ponto, paradas: list[Ponto]) -> list[Ponto]:
    """Ordena as paradas sempre indo para a mais próxima da atual."""
    restantes = list(paradas)
    ordem: list[Ponto] = []
    atual = inicio
    while restantes:
        prox = min(restantes, key=lambda p: haversine_km(atual, p))
        restantes.remove(prox)
        ordem.append(prox)
        atual = prox
    return ordem


def dois_opt(caminho: list[Ponto]) -> list[Ponto]:
    """
    Melhora o caminho trocando trechos (2-opt).
    O primeiro e o último ponto (garagem e escola) ficam fixos.
    """
    c = list(caminho)
    n = len(c)
    melhorou = True
    while melhorou:
        melhorou = False
        for i in range(1, n - 2):
            for j in range(i + 1, n - 1):
                a, b = c[i - 1], c[i]
                d, e = c[j], c[j + 1]
                delta = (
                    haversine_km(a, d) + haversine_km(b, e)
                    - haversine_km(a, b) - haversine_km(d, e)
                )
                if delta < -1e-9:
                    c[i : j + 1] = reversed(c[i : j + 1])
                    melhorou = True
    return c


def dividir_em_viagens(
    garagem: Ponto, paradas: list[Ponto], capacidade: int
) -> list[list[Ponto]]:
    """Agrupa paradas em viagens sem passar da capacidade do ônibus."""
    for p in paradas:
        if p.alunos > capacidade:
            raise ValueError(
                f"A parada '{p.nome}' tem {p.alunos} alunos, "
                f"mais que a capacidade ({capacidade})."
            )
    ordem = vizinho_mais_proximo(garagem, paradas)
    viagens: list[list[Ponto]] = []
    atual: list[Ponto] = []
    lotacao = 0
    for p in ordem:
        if lotacao + p.alunos > capacidade:
            viagens.append(atual)
            atual, lotacao = [], 0
        atual.append(p)
        lotacao += p.alunos
    if atual:
        viagens.append(atual)
    return viagens


# --------------------------------------------------------------------------
# Estimativas
# --------------------------------------------------------------------------
def estimar_rota(
    numero: int,
    caminho: list[Ponto],
    velocidade_kmh: float = VELOCIDADE_MEDIA_KMH,
) -> Rota:
    """Calcula distância, duração e horário (em minutos) de cada chegada."""
    dist_reta = custo_caminho(caminho)
    dist_estrada = dist_reta * FATOR_SINUOSIDADE
    t = 0.0
    chegadas = [0.0]
    for a, b in zip(caminho, caminho[1:]):
        t += haversine_km(a, b) * FATOR_SINUOSIDADE / velocidade_kmh * 60
        chegadas.append(round(t, 1))
        if b.alunos > 0:  # tempo parado embarcando
            t += TEMPO_PARADA_MIN + b.alunos * TEMPO_POR_ALUNO_MIN
    return Rota(
        numero=numero,
        pontos=caminho,
        distancia_km=round(dist_reta, 2),
        distancia_estrada_km=round(dist_estrada, 2),
        duracao_min=round(t, 1),
        alunos=sum(p.alunos for p in caminho),
        chegadas_min=chegadas,
    )


def planejar_rotas(
    garagem: Ponto, escola: Ponto, paradas: list[Ponto], capacidade: int
) -> list[Rota]:
    """Pipeline completo: divide em viagens, otimiza e estima cada uma."""
    rotas = []
    for i, grupo in enumerate(dividir_em_viagens(garagem, paradas, capacidade), 1):
        caminho = [garagem, *grupo, escola]
        caminho = dois_opt(caminho)
        rotas.append(estimar_rota(i, caminho))
    return rotas


# --------------------------------------------------------------------------
# Simulação de GPS
# --------------------------------------------------------------------------
def simular_gps(
    rota: Rota,
    velocidade_kmh: float = VELOCIDADE_MEDIA_KMH,
    intervalo_s: int = 10,
) -> Iterator[dict]:
    """
    Gera "leituras de GPS" do ônibus percorrendo a rota, uma a cada
    `intervalo_s` segundos. Em um projeto real, esses dados viriam de um
    módulo GPS (NMEA) ou do app do motorista.
    """
    t = 0
    p0 = rota.pontos[0]
    yield {"t_s": t, "lat": p0.lat, "lon": p0.lon, "vel_kmh": 0.0,
           "evento": f"saída: {p0.nome}"}
    passo_m = velocidade_kmh / 3.6 * intervalo_s

    for a, b in zip(rota.pontos, rota.pontos[1:]):
        dist_m = haversine_km(a, b) * 1000 * FATOR_SINUOSIDADE
        n = max(1, math.ceil(dist_m / passo_m))
        for k in range(1, n):
            f = k / n
            t += intervalo_s
            yield {
                "t_s": t,
                "lat": round(a.lat + (b.lat - a.lat) * f, 6),
                "lon": round(a.lon + (b.lon - a.lon) * f, 6),
                "vel_kmh": velocidade_kmh,
                "evento": None,
            }
        t += intervalo_s
        yield {"t_s": t, "lat": b.lat, "lon": b.lon, "vel_kmh": velocidade_kmh,
               "evento": f"chegada: {b.nome}"}
        if b.alunos > 0:
            t += int((TEMPO_PARADA_MIN + b.alunos * TEMPO_POR_ALUNO_MIN) * 60)
            yield {"t_s": t, "lat": b.lat, "lon": b.lon, "vel_kmh": 0.0,
                   "evento": f"embarque de {b.alunos} aluno(s) em {b.nome}"}


# --------------------------------------------------------------------------
# Exportação
# --------------------------------------------------------------------------
def para_geojson(rotas: list[Rota]) -> dict:
    features = []
    for r in rotas:
        features.append({
            "type": "Feature",
            "properties": {
                "tipo": "rota", "viagem": r.numero,
                "distancia_estrada_km": r.distancia_estrada_km,
                "duracao_min": r.duracao_min, "alunos": r.alunos,
            },
            "geometry": {
                "type": "LineString",
                "coordinates": [[p.lon, p.lat] for p in r.pontos],
            },
        })
        for ordem, p in enumerate(r.pontos):
            features.append({
                "type": "Feature",
                "properties": {"tipo": "parada", "viagem": r.numero,
                               "ordem": ordem, "nome": p.nome, "alunos": p.alunos},
                "geometry": {"type": "Point", "coordinates": [p.lon, p.lat]},
            })
    return {"type": "FeatureCollection", "features": features}


_TEMPLATE_HTML = """<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8">
<title>Rota Escolar</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">
<style>html,body,#mapa{height:100%;margin:0}</style></head>
<body><div id="mapa"></div>
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<script>
const rotas = __DADOS__;
const cores = ["#d62828", "#1d70b8", "#2a9d8f", "#f77f00", "#6a4c93"];
const mapa = L.map("mapa");
L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png",
  {maxZoom: 19, attribution: "&copy; OpenStreetMap"}).addTo(mapa);
const todos = [];
rotas.forEach((r, i) => {
  const cor = cores[i % cores.length];
  const coords = r.pontos.map(p => [p.lat, p.lon]);
  L.polyline(coords, {color: cor, weight: 4}).addTo(mapa)
    .bindPopup(`Viagem ${r.numero}: ${r.distancia_estrada_km} km, ` +
               `${r.duracao_min} min, ${r.alunos} alunos`);
  r.pontos.forEach((p, k) => {
    todos.push([p.lat, p.lon]);
    L.circleMarker([p.lat, p.lon], {radius: 7, color: cor, fillOpacity: .9})
      .addTo(mapa)
      .bindPopup(`<b>${p.nome}</b><br>Viagem ${r.numero} - ponto ${k}` +
                 `<br>Alunos: ${p.alunos}<br>Chegada: ${r.chegadas_min[k]} min`);
  });
});
mapa.fitBounds(todos, {padding: [30, 30]});
</script></body></html>
"""


def para_html(rotas: list[Rota]) -> str:
    dados = [
        {
            "numero": r.numero,
            "distancia_estrada_km": r.distancia_estrada_km,
            "duracao_min": r.duracao_min,
            "alunos": r.alunos,
            "chegadas_min": r.chegadas_min,
            "pontos": [p.__dict__ for p in r.pontos],
        }
        for r in rotas
    ]
    # "</" é escapado para o JSON nunca fechar a tag <script> por engano.
    js = json.dumps(dados, ensure_ascii=False).replace("</", "<\\/")
    return _TEMPLATE_HTML.replace("__DADOS__", js)


# --------------------------------------------------------------------------
# Entrada / CLI
# --------------------------------------------------------------------------
def carregar(caminho: str | Path) -> tuple[Ponto, Ponto, list[Ponto], int]:
    dados = json.loads(Path(caminho).read_text(encoding="utf-8"))
    garagem = Ponto(**dados["garagem"])
    escola = Ponto(**dados["escola"])
    paradas = [Ponto(**p) for p in dados["paradas"]]
    return garagem, escola, paradas, int(dados.get("capacidade", 40))


def main() -> None:
    ap = argparse.ArgumentParser(description="Planejador de rota escolar rural")
    ap.add_argument("entrada", help="arquivo JSON com garagem, escola e paradas")
    ap.add_argument("--html", help="salva mapa HTML (Leaflet)")
    ap.add_argument("--geojson", help="salva rota em GeoJSON")
    ap.add_argument("--simular", action="store_true",
                    help="imprime leituras simuladas de GPS")
    ap.add_argument("--intervalo", type=int, default=10,
                    help="segundos entre leituras na simulação (padrão: 10)")
    args = ap.parse_args()

    garagem, escola, paradas, capacidade = carregar(args.entrada)
    rotas = planejar_rotas(garagem, escola, paradas, capacidade)

    print(f"Capacidade do ônibus: {capacidade} | Paradas: {len(paradas)} "
          f"| Viagens: {len(rotas)}\n")
    for r in rotas:
        print(f"== Viagem {r.numero}: {r.distancia_estrada_km} km, "
              f"{r.duracao_min} min, {r.alunos} alunos ==")
        for p, t in zip(r.pontos, r.chegadas_min):
            extra = f" ({p.alunos} alunos)" if p.alunos else ""
            print(f"  +{t:5.1f} min  {p.nome}{extra}")
        print()

    if args.geojson:
        Path(args.geojson).write_text(
            json.dumps(para_geojson(rotas), ensure_ascii=False, indent=2),
            encoding="utf-8")
        print(f"GeoJSON salvo em {args.geojson}")
    if args.html:
        Path(args.html).write_text(para_html(rotas), encoding="utf-8")
        print(f"Mapa salvo em {args.html}")
    if args.simular:
        for r in rotas:
            print(f"\n--- GPS simulado: viagem {r.numero} ---")
            for leitura in simular_gps(r, intervalo_s=args.intervalo):
                if leitura["evento"]:
                    print(f"t={leitura['t_s']:>5}s  "
                          f"({leitura['lat']:.5f}, {leitura['lon']:.5f})  "
                          f"{leitura['evento']}")


if __name__ == "__main__":
    main()
