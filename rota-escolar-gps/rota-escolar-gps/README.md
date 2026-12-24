# 🚌 Rota Escolar GPS

Planejador de rotas para **ônibus escolar rural** (zona rural / interior), feito em Python puro.

Dado o ponto de saída (garagem), a escola e as paradas com a quantidade de alunos, o programa:

- divide as paradas em **viagens** respeitando a capacidade do ônibus;
- **otimiza a ordem** das paradas (vizinho mais próximo + 2-opt);
- estima **distância, tempo e horário de chegada** em cada parada;
- **simula o GPS** do ônibus percorrendo a rota;
- gera **GeoJSON** e um **mapa HTML** (Leaflet/OpenStreetMap).

## Requisitos

- Python 3.9+
- Nenhuma dependência para rodar. Para os testes: `pip install -r requirements.txt`

## Como usar

```bash
# Ver o plano no terminal
python rota_escolar.py paradas_exemplo.json

# Gerar mapa (abra o mapa.html no navegador) e GeoJSON
python rota_escolar.py paradas_exemplo.json --html mapa.html --geojson rota.geojson

# Simular leituras de GPS (uma a cada 10 s)
python rota_escolar.py paradas_exemplo.json --simular --intervalo 10
```

## Formato do JSON de entrada

```json
{
  "capacidade": 20,
  "garagem": {"nome": "Garagem", "lat": -7.17, "lon": -35.87},
  "escola":  {"nome": "Escola",  "lat": -7.19, "lon": -35.83},
  "paradas": [
    {"nome": "Sítio Barra", "lat": -7.15, "lon": -35.88, "alunos": 4}
  ]
}
```

As coordenadas do exemplo são **fictícias** — troque pelas reais da sua região
(dá para pegar no Google Maps clicando com o botão direito no local).

## Testes

```bash
pip install -r requirements.txt
pytest
```

## Como funciona

| Etapa | Técnica |
|---|---|
| Distância entre pontos | Fórmula de Haversine |
| Distância na estrada | Linha reta × fator de sinuosidade (1,3) |
| Ordem das paradas | Vizinho mais próximo, depois 2-opt (garagem e escola fixas) |
| Capacidade | Agrupamento sequencial até lotar o ônibus |
| Tempo | Velocidade média 30 km/h + tempo de parada + tempo por aluno |

Os parâmetros ficam no topo do `rota_escolar.py` (`VELOCIDADE_MEDIA_KMH`, `FATOR_SINUOSIDADE`, etc.).

## Limitações e próximos passos

- A distância usa linha reta × fator. Para rotas reais por estrada, dá para integrar
  o [OSRM](https://project-osrm.org/) ou o OpenRouteService.
- O GPS aqui é simulado. Para GPS real: ler um módulo NMEA via `pyserial`
  ou receber a posição de um app do motorista por API.
- Ideias: aviso de "ônibus chegando" para os pais, horários por turno,
  várias linhas/ônibus, interface web com Flask/FastAPI.

## Licença

Escolha uma licença para o seu repositório (ex.: MIT) e adicione o arquivo `LICENSE`.
