package main

import (
	"encoding/json"
	"os"
	"testing"
	"time"
)

// Vetores gerados por apps/ml/engine.py (ver edge/testdata/paridade.json).
func TestParidadeComPython(t *testing.T) {
	raw, err := os.ReadFile("testdata/paridade.json")
	if err != nil {
		t.Skip("testdata/paridade.json ausente")
	}
	var cases struct {
		Params modelParams `json:"params"`
		Cases  []struct {
			Payload map[string]any `json:"payload"`
			Scores  []*float64     `json:"scores"`
			Flags   []bool         `json:"flags"`
			Times   []string       `json:"times"`
		} `json:"cases"`
	}
	if err := json.Unmarshal(raw, &cases); err != nil {
		t.Fatal(err)
	}
	for i, c := range cases.Cases {
		readings := expandReadings(c.Payload, time.Date(2026, 1, 1, 0, 0, 0, 0, time.UTC))
		if len(readings) != len(c.Scores) {
			t.Fatalf("caso %d: %d leituras, esperado %d", i, len(readings), len(c.Scores))
		}
		for j, r := range readings {
			got := scoreReading(cases.Params, r.Values)
			want := c.Scores[j]
			if (got.Score == nil) != (want == nil) || (want != nil && *got.Score != *want) {
				t.Fatalf("caso %d leitura %d: score %v, esperado %v", i, j, got.Score, want)
			}
			if got.Anomaly != c.Flags[j] {
				t.Fatalf("caso %d leitura %d: anomalia %v, esperado %v", i, j, got.Anomaly, c.Flags[j])
			}
			expected, _ := time.Parse(time.RFC3339Nano, c.Times[j])
			if !r.At.Equal(expected) {
				t.Fatalf("caso %d leitura %d: instante %v, esperado %v", i, j, r.At, expected)
			}
		}
	}
}

func TestBrokerURL(t *testing.T) {
	for raw, want := range map[string]int{"mqtt://127.0.0.1": 1883, "ws://h/mqtt": 80, "wss://h": 443, "127.0.0.1:1884": 1884} {
		got, err := parseBrokerURL(raw)
		if err != nil || got.port != want {
			t.Fatalf("%s: porta %d erro %v", raw, got.port, err)
		}
	}
	if _, err := parseBrokerURL("http://x"); err == nil {
		t.Fatal("http:// deveria ser recusado")
	}
}
