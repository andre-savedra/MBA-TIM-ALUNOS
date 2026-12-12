package main

// Motor puro do detector ``rms-z-v1``. É o porte fiel de
// backend/apps/ml/engine.py + backend/apps/telemetry/services.py
// (expand_readings). O teste de paridade compara este motor com
// parity_vectors.json gerado pelo backend.

import (
	"fmt"
	"math"
	"sort"
	"strings"
	"time"
)

const (
	methodName            = "rms-z-v1"
	stdEpsilon            = 1e-9
	maxReadingsPerPayload = 5000
)

// Stat é a média/desvio de uma variável, como gravado pelo backend.
type Stat struct {
	Mean  float64 `json:"mean"`
	Std   float64 `json:"std"`
	Count int     `json:"count"`
}

// Contribution é o z-score de uma variável na leitura avaliada.
type Contribution struct {
	Variable string  `json:"variable"`
	Z        float64 `json:"z"`
	Value    float64 `json:"value"`
}

// Reading é uma linha expandida de um payload JSON.
type Reading struct {
	T time.Time      `json:"t"`
	V map[string]any `json:"v"`
}

// SequenceState é o estado da regra de persistência entre leituras.
type SequenceState struct {
	LastReadingAt *time.Time `json:"last_reading_at,omitempty"`
	Consecutive   int        `json:"consecutive"`
	Evaluated     int        `json:"evaluated"`
	LastScore     *float64   `json:"last_score,omitempty"`
	LastStatus    string     `json:"last_status"`
}

// Step é o resultado de aplicar uma leitura à sequência.
type Step struct {
	Ignored bool          `json:"ignored"`
	Anomaly bool          `json:"anomaly"`
	Episode bool          `json:"episode"`
	State   SequenceState `json:"state"`
}

// parseISOTime aceita ISO 8601 com ou sem fuso (sem fuso = UTC), como o
// parse_time/parse_datetime do backend.
func parseISOTime(value string) (time.Time, bool) {
	text := strings.TrimSpace(value)
	if text == "" {
		return time.Time{}, false
	}
	layouts := []string{
		time.RFC3339Nano,
		"2006-01-02T15:04:05",
		"2006-01-02T15:04:05.999999999",
		"2006-01-02 15:04:05",
		"2006-01-02 15:04:05.999999999",
		"2006-01-02",
	}
	for _, layout := range layouts {
		parsed, err := time.Parse(layout, text)
		if err == nil {
			return parsed.UTC(), true
		}
	}
	return time.Time{}, false
}

// formatISO reproduz o isoformat() do Python em UTC (microssegundos apenas
// quando existem, sempre com 6 dígitos).
func formatISO(moment time.Time) string {
	moment = moment.UTC()
	base := moment.Format("2006-01-02T15:04:05")
	if micros := moment.Nanosecond() / 1000; micros != 0 {
		return fmt.Sprintf("%s.%06d+00:00", base, micros)
	}
	return base + "+00:00"
}

func lastPathSegment(path string) string {
	if index := strings.LastIndex(path, "."); index >= 0 {
		return path[index+1:]
	}
	return path
}

func cloneRow(row map[string]any) map[string]any {
	merged := make(map[string]any, len(row))
	for key, value := range row {
		merged[key] = value
	}
	return merged
}

// expandTree espelha _expand_tree: objetos viram caminhos com ponto, listas
// de objetos viram uma linha por elemento com "[]" no caminho, listas de
// valores simples permanecem como valor e o total é limitado a 5000 linhas.
func expandTree(value any, path string) []map[string]any {
	switch typed := value.(type) {
	case map[string]any:
		rows := []map[string]any{{}}
		keys := make([]string, 0, len(typed))
		for key := range typed {
			keys = append(keys, key)
		}
		sort.Strings(keys)
		for _, key := range keys {
			child := typed[key]
			childPath := key
			if path != "" {
				childPath = path + "." + key
			}
			childRows := expandTree(child, childPath)
			if len(childRows) == 0 {
				continue
			}
			combined := make([]map[string]any, 0, len(rows)*len(childRows))
			for _, row := range rows {
				for _, extra := range childRows {
					merged := cloneRow(row)
					for name, item := range extra {
						merged[name] = item
					}
					combined = append(combined, merged)
					if len(combined) >= maxReadingsPerPayload {
						break
					}
				}
				if len(combined) >= maxReadingsPerPayload {
					break
				}
			}
			rows = combined
		}
		return rows

	case []any:
		if len(typed) > 0 {
			allObjects := true
			for _, item := range typed {
				if _, ok := item.(map[string]any); !ok {
					allObjects = false
					break
				}
			}
			if allObjects {
				expanded := make([]map[string]any, 0, len(typed))
				for _, item := range typed {
					expanded = append(expanded, expandTree(item, path+"[]")...)
					if len(expanded) >= maxReadingsPerPayload {
						break
					}
				}
				if len(expanded) > maxReadingsPerPayload {
					expanded = expanded[:maxReadingsPerPayload]
				}
				return expanded
			}
		}
		return []map[string]any{{path: typed}}

	default:
		return []map[string]any{{path: value}}
	}
}

// readingTimestamp escolhe o caminho mais profundo cujo último segmento é
// exatamente "timestamp" e cujo valor é uma string ISO; senão usa receivedAt.
func readingTimestamp(values map[string]any, receivedAt time.Time) time.Time {
	bestDepth := -1
	bestPath := ""
	var best time.Time
	for path, value := range values {
		if lastPathSegment(path) != "timestamp" {
			continue
		}
		text, ok := value.(string)
		if !ok {
			continue
		}
		parsed, ok := parseISOTime(text)
		if !ok {
			continue
		}
		depth := strings.Count(path, ".")
		if bestDepth < 0 || depth > bestDepth || (depth == bestDepth && path < bestPath) {
			bestDepth = depth
			bestPath = path
			best = parsed
		}
	}
	if bestDepth >= 0 {
		return best
	}
	if receivedAt.IsZero() {
		return time.Now().UTC()
	}
	return receivedAt.UTC()
}

// expandReadings converte um payload JSON em leituras ordenáveis.
func expandReadings(payload any, receivedAt time.Time) []Reading {
	var rows []map[string]any
	switch payload.(type) {
	case map[string]any, []any:
		rows = expandTree(payload, "")
	default:
		rows = []map[string]any{{"value": payload}}
	}
	if len(rows) > maxReadingsPerPayload {
		rows = rows[:maxReadingsPerPayload]
	}
	readings := make([]Reading, 0, len(rows))
	for _, row := range rows {
		if len(row) == 0 {
			continue
		}
		readings = append(readings, Reading{
			T: readingTimestamp(row, receivedAt),
			V: row,
		})
	}
	return readings
}

// numericValues mantém apenas números (booleanos não são variáveis).
func numericValues(values map[string]any) map[string]float64 {
	result := make(map[string]float64, len(values))
	for name, value := range values {
		switch typed := value.(type) {
		case float64:
			result[name] = typed
		case float32:
			result[name] = float64(typed)
		case int:
			result[name] = float64(typed)
		case int64:
			result[name] = float64(typed)
		case jsonNumber:
			parsed, err := typed.Float64()
			if err == nil {
				result[name] = parsed
			}
		}
	}
	return result
}

// jsonNumber evita acoplar o motor a encoding/json mantendo suporte a
// json.Number (usado quando o decoder é configurado com UseNumber).
type jsonNumber interface {
	Float64() (float64, error)
}

// computeScore calcula o RMS dos z-scores das variáveis presentes na leitura.
// std <= 1e-9 é ignorado; contribuições ordenadas por -|z| e depois por nome.
func computeScore(values map[string]float64, stats map[string]Stat) (float64, bool, []Contribution) {
	names := make([]string, 0, len(stats))
	for name := range stats {
		names = append(names, name)
	}
	sort.Strings(names)

	squared := make([]float64, 0, len(names))
	contributions := make([]Contribution, 0, len(names))
	for _, name := range names {
		value, present := values[name]
		if !present {
			continue
		}
		stat := stats[name]
		if stat.Std <= stdEpsilon {
			continue
		}
		z := (value - stat.Mean) / stat.Std
		squared = append(squared, z*z)
		contributions = append(contributions, Contribution{Variable: name, Z: z, Value: value})
	}
	if len(squared) == 0 {
		return 0, false, []Contribution{}
	}
	sort.SliceStable(contributions, func(i, j int) bool {
		left := math.Abs(contributions[i].Z)
		right := math.Abs(contributions[j].Z)
		if left != right {
			return left > right
		}
		return contributions[i].Variable < contributions[j].Variable
	})
	total := 0.0
	for _, item := range squared {
		total += item
	}
	return math.Sqrt(total / float64(len(squared))), true, contributions
}

// sequenceStep aplica a regra de persistência usada pelo background e pelo edge.
// Instantes <= o último são ignorados; intervalo > maxGap zera a contagem;
// leitura anômala incrementa e normal zera; o episódio nasce na N-ésima seguida.
func sequenceStep(state SequenceState, score *float64, threshold float64, readingTime time.Time, persistence, maxGap int) Step {
	readingTime = readingTime.UTC()
	if state.LastReadingAt != nil && !readingTime.After(*state.LastReadingAt) {
		return Step{Ignored: true, State: state}
	}
	consecutive := state.Consecutive
	if state.LastReadingAt != nil && readingTime.Sub(*state.LastReadingAt) > time.Duration(maxGap)*time.Minute {
		consecutive = 0
	}
	anomaly := score != nil && *score >= threshold
	if anomaly {
		consecutive++
	} else {
		consecutive = 0
	}
	if persistence < 1 {
		persistence = 1
	}
	episode := anomaly && consecutive == persistence
	status := "ok"
	if anomaly {
		status = "anomalia"
	}
	moment := readingTime
	newState := SequenceState{
		LastReadingAt: &moment,
		Consecutive:   consecutive,
		Evaluated:     state.Evaluated + 1,
		LastScore:     score,
		LastStatus:    status,
	}
	return Step{Anomaly: anomaly, Episode: episode, State: newState}
}
