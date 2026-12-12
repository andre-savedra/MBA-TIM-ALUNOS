package main

import (
	"encoding/json"
	"math"
	"os"
	"path/filepath"
	"reflect"
	"sort"
	"testing"
	"time"
)

// ---------------------------------------------------------------------------
// Vetores de paridade gerados pelo backend (apps/ml/parity.py).
// ---------------------------------------------------------------------------

type parityModel struct {
	Method        string          `json:"method"`
	Threshold     float64         `json:"threshold"`
	Stats         map[string]Stat `json:"stats"`
	Persistence   int             `json:"persistence"`
	MaxGapMinutes int             `json:"max_gap_minutes"`
}

type parityPayload struct {
	ReceivedAt string          `json:"received_at"`
	Payload    json.RawMessage `json:"payload"`
}

type parityExpectedReading struct {
	T string         `json:"t"`
	V map[string]any `json:"v"`
}

type parityExpected struct {
	T             string         `json:"t"`
	Score         *float64       `json:"score"`
	Contributions []Contribution `json:"contributions"`
	Anomaly       bool           `json:"anomaly"`
	Episode       bool           `json:"episode"`
	Ignored       bool           `json:"ignored"`
}

type parityCase struct {
	Name             string                  `json:"name"`
	Model            parityModel             `json:"model"`
	Payloads         []parityPayload         `json:"payloads"`
	ExpectedReadings []parityExpectedReading `json:"expected_readings"`
	Expected         []parityExpected        `json:"expected"`
}

type parityVectors struct {
	Method string       `json:"method"`
	Cases  []parityCase `json:"cases"`
}

func loadParityVectors(t *testing.T) parityVectors {
	t.Helper()
	candidates := []string{
		"parity_vectors.json",
		filepath.Join("..", "parity_vectors.json"),
	}
	var data []byte
	var err error
	for _, candidate := range candidates {
		data, err = os.ReadFile(candidate)
		if err == nil {
			var vectors parityVectors
			if err := json.Unmarshal(data, &vectors); err != nil {
				t.Fatalf("parity_vectors.json inválido: %v", err)
			}
			if len(vectors.Cases) == 0 {
				t.Fatalf("parity_vectors.json sem casos")
			}
			return vectors
		}
	}
	t.Fatalf("não foi possível ler parity_vectors.json: %v", err)
	return parityVectors{}
}

func TestParityWithBackend(t *testing.T) {
	vectors := loadParityVectors(t)
	if vectors.Method != methodName {
		t.Fatalf("método dos vetores = %q, esperado %q", vectors.Method, methodName)
	}

	for _, testCase := range vectors.Cases {
		testCase := testCase
		t.Run(testCase.Name, func(t *testing.T) {
			if testCase.Model.Method != methodName {
				t.Fatalf("método do caso = %q", testCase.Model.Method)
			}

			readings := make([]Reading, 0, len(testCase.ExpectedReadings))
			for index, item := range testCase.Payloads {
				receivedAt, ok := parseISOTime(item.ReceivedAt)
				if !ok {
					t.Fatalf("payload %d: received_at inválido: %q", index, item.ReceivedAt)
				}
				var payload any
				if err := json.Unmarshal(item.Payload, &payload); err != nil {
					t.Fatalf("payload %d: JSON inválido: %v", index, err)
				}
				readings = append(readings, expandReadings(payload, receivedAt)...)
			}
			sort.SliceStable(readings, func(i, j int) bool {
				return readings[i].T.Before(readings[j].T)
			})

			if len(readings) != len(testCase.ExpectedReadings) {
				t.Fatalf("leituras = %d, esperado %d", len(readings), len(testCase.ExpectedReadings))
			}
			for index, expected := range testCase.ExpectedReadings {
				wantTime, ok := parseISOTime(expected.T)
				if !ok {
					t.Fatalf("leitura %d: t inválido: %q", index, expected.T)
				}
				if !readings[index].T.Equal(wantTime) {
					t.Errorf(
						"leitura %d: t = %s, esperado %s",
						index, formatISO(readings[index].T), expected.T,
					)
				}
				if !reflect.DeepEqual(readings[index].V, expected.V) {
					t.Errorf(
						"leitura %d: v = %#v, esperado %#v",
						index, readings[index].V, expected.V,
					)
				}
			}

			if len(testCase.Expected) != len(readings) {
				t.Fatalf(
					"expected = %d, leituras = %d", len(testCase.Expected), len(readings),
				)
			}
			state := SequenceState{}
			for index, reading := range readings {
				expected := testCase.Expected[index]
				values := numericValues(reading.V)
				score, hasScore, contributions := computeScore(values, testCase.Model.Stats)

				var scorePointer *float64
				if hasScore {
					value := score
					scorePointer = &value
				}
				step := sequenceStep(
					state,
					scorePointer,
					testCase.Model.Threshold,
					reading.T,
					testCase.Model.Persistence,
					testCase.Model.MaxGapMinutes,
				)
				state = step.State

				if expected.Score == nil {
					if hasScore {
						t.Errorf("leitura %d: score = %v, esperado null", index, score)
					}
				} else if !hasScore {
					t.Errorf("leitura %d: sem score, esperado %v", index, *expected.Score)
				} else if math.Abs(score-*expected.Score) > 1e-9 {
					t.Errorf("leitura %d: score = %.17g, esperado %.17g", index, score, *expected.Score)
				}

				if len(contributions) != len(expected.Contributions) {
					t.Errorf(
						"leitura %d: %d contribuições, esperado %d (%v vs %v)",
						index, len(contributions), len(expected.Contributions),
						contributions, expected.Contributions,
					)
				} else {
					for position := range contributions {
						got := contributions[position]
						want := expected.Contributions[position]
						if got.Variable != want.Variable {
							t.Errorf(
								"leitura %d: contribuição %d = %q, esperado %q",
								index, position, got.Variable, want.Variable,
							)
						}
						if math.Abs(got.Z-want.Z) > 1e-9 {
							t.Errorf(
								"leitura %d: z[%s] = %.17g, esperado %.17g",
								index, got.Variable, got.Z, want.Z,
							)
						}
						if math.Abs(got.Value-want.Value) > 1e-9 {
							t.Errorf(
								"leitura %d: valor[%s] = %.17g, esperado %.17g",
								index, got.Variable, got.Value, want.Value,
							)
						}
					}
				}

				if step.Anomaly != expected.Anomaly {
					t.Errorf("leitura %d: anomaly = %v, esperado %v", index, step.Anomaly, expected.Anomaly)
				}
				if step.Episode != expected.Episode {
					t.Errorf("leitura %d: episode = %v, esperado %v", index, step.Episode, expected.Episode)
				}
				if step.Ignored != expected.Ignored {
					t.Errorf("leitura %d: ignored = %v, esperado %v", index, step.Ignored, expected.Ignored)
				}
			}
		})
	}
}

func TestParseBrokerURL(t *testing.T) {
	cases := []struct {
		raw    string
		scheme string
		host   string
		port   int
		path   string
		tls    bool
	}{
		{"ws://host:80/mqtt", "ws", "host", 80, "/mqtt", false},
		{"wss://host/mqtt", "wss", "host", 443, "/mqtt", true},
		{"mqtt://host:1883", "mqtt", "host", 1883, "", false},
		{"mqtts://host", "mqtts", "host", 8883, "", true},
		{"ws://host", "ws", "host", 80, "/mqtt", false},
		{"wss://host:8443/ws", "wss", "host", 8443, "/ws", true},
		{"mqtt://host:2883", "mqtt", "host", 2883, "", false},
		{"127.0.0.1:1883", "mqtt", "127.0.0.1", 1883, "", false},
		{"localhost:1884", "mqtt", "localhost", 1884, "", false},
	}
	for _, testCase := range cases {
		parsed, err := parseBrokerURL(testCase.raw)
		if err != nil {
			t.Errorf("parseBrokerURL(%q): erro inesperado: %v", testCase.raw, err)
			continue
		}
		if parsed.Scheme != testCase.scheme ||
			parsed.Host != testCase.host ||
			parsed.Port != testCase.port ||
			parsed.Path != testCase.path ||
			parsed.TLS != testCase.tls {
			t.Errorf(
				"parseBrokerURL(%q) = {%s %s %d %q tls=%v}, esperado {%s %s %d %q tls=%v}",
				testCase.raw,
				parsed.Scheme, parsed.Host, parsed.Port, parsed.Path, parsed.TLS,
				testCase.scheme, testCase.host, testCase.port, testCase.path, testCase.tls,
			)
		}
	}

	invalid := []string{"", "http://host", "mqtt://", "ws://host:99999"}
	for _, raw := range invalid {
		if _, err := parseBrokerURL(raw); err == nil {
			t.Errorf("parseBrokerURL(%q) deveria falhar", raw)
		}
	}
}

func TestSequenceStepRules(t *testing.T) {
	threshold := 1.0
	score := 2.0
	base := time.Date(2026, 12, 12, 10, 0, 0, 0, time.UTC)
	state := SequenceState{}

	step := sequenceStep(state, &score, threshold, base, 3, 30)
	if !step.Anomaly || step.Episode || step.Ignored || step.State.Consecutive != 1 {
		t.Fatalf("primeira leitura anômala inesperada: %+v", step)
	}
	state = step.State

	// Instante repetido é ignorado e não altera o estado.
	step = sequenceStep(state, &score, threshold, base, 3, 30)
	if !step.Ignored || step.State.Consecutive != 1 {
		t.Fatalf("instante repetido deveria ser ignorado: %+v", step)
	}
	state = step.State

	step = sequenceStep(state, &score, threshold, base.Add(time.Minute), 3, 30)
	if step.Episode || step.State.Consecutive != 2 {
		t.Fatalf("segunda leitura não deveria abrir episódio: %+v", step)
	}
	state = step.State

	step = sequenceStep(state, &score, threshold, base.Add(2*time.Minute), 3, 30)
	if !step.Episode || step.State.Consecutive != 3 {
		t.Fatalf("terceira leitura deveria abrir episódio: %+v", step)
	}
	state = step.State

	// Leitura normal zera a contagem.
	normal := 0.0
	step = sequenceStep(state, &normal, threshold, base.Add(3*time.Minute), 3, 30)
	if step.Anomaly || step.Episode || step.State.Consecutive != 0 {
		t.Fatalf("leitura normal deveria zerar a contagem: %+v", step)
	}
	state = step.State

	// Intervalo maior que max_gap zera a contagem antes de avaliar.
	step = sequenceStep(state, &score, threshold, base.Add(2*time.Hour), 3, 30)
	if step.State.Consecutive != 1 || step.Episode {
		t.Fatalf("intervalo grande deveria zerar a contagem: %+v", step)
	}
	state = step.State

	// Sem score (variáveis ausentes) conta como leitura normal.
	step = sequenceStep(state, nil, threshold, base.Add(3*time.Hour), 3, 30)
	if step.Anomaly || step.State.Consecutive != 0 || step.State.LastScore != nil {
		t.Fatalf("leitura sem score deveria zerar a contagem: %+v", step)
	}
}

func TestComputeScoreRules(t *testing.T) {
	stats := map[string]Stat{
		"a":      {Mean: 10, Std: 2, Count: 10},
		"b":      {Mean: 5, Std: 0, Count: 10}, // constante: ignorada
		"c":      {Mean: 0, Std: 2, Count: 10},
		"d":      {Mean: 0, Std: 1, Count: 10},
		"absent": {Mean: 0, Std: 1, Count: 10},
	}
	values := map[string]float64{"a": 12, "b": 5, "c": 0, "d": -3}

	score, hasScore, contributions := computeScore(values, stats)
	if !hasScore {
		t.Fatal("esperava score")
	}
	// z: a=1, c=0, d=-3 -> sqrt((1+0+9)/3)
	want := math.Sqrt(10.0 / 3.0)
	if math.Abs(score-want) > 1e-12 {
		t.Fatalf("score = %.17g, esperado %.17g", score, want)
	}
	if len(contributions) != 3 {
		t.Fatalf("contribuições = %d, esperado 3", len(contributions))
	}
	if contributions[0].Variable != "d" || contributions[1].Variable != "a" || contributions[2].Variable != "c" {
		t.Fatalf("ordem das contribuições inesperada: %+v", contributions)
	}

	onlyConstant := map[string]float64{"b": 5}
	if _, hasScore, contributions := computeScore(onlyConstant, stats); hasScore || len(contributions) != 0 {
		t.Fatalf("sem variável válida não deveria haver score: %v %v", hasScore, contributions)
	}
}
