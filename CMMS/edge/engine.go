package main

// Mesma conta de apps/ml/engine.py (método rms-z-v1). Mantenha as duas iguais.

import (
	"math"
	"sort"
	"strings"
	"time"
)

type variableStat struct {
	Name string  `json:"name"`
	Mean float64 `json:"mean"`
	Std  float64 `json:"std"`
}

type modelParams struct {
	Method    string         `json:"method"`
	Variables []variableStat `json:"variables"`
	Threshold float64        `json:"threshold"`
}

type contribution struct {
	Variable string  `json:"variable"`
	Z        float64 `json:"z"`
	Value    float64 `json:"value"`
}

type scoreResult struct {
	Score         *float64       `json:"score"`
	Anomaly       bool           `json:"anomaly"`
	Contributions []contribution `json:"contributions"`
}

type reading struct {
	At     time.Time
	Values map[string]any
}

const maxRows = 5000

// expand abre listas de objetos em uma linha por elemento ("data[].data.velX").
func expand(value any, prefix string) []map[string]any {
	switch typed := value.(type) {
	case map[string]any:
		rows := []map[string]any{{}}
		keys := make([]string, 0, len(typed))
		for key := range typed {
			keys = append(keys, key)
		}
		sort.Strings(keys)
		for _, key := range keys {
			path := key
			if prefix != "" {
				path = prefix + "." + key
			}
			sub := expand(typed[key], path)
			next := make([]map[string]any, 0, len(rows)*len(sub))
			for _, row := range rows {
				for _, extra := range sub {
					merged := make(map[string]any, len(row)+len(extra))
					for k, v := range row {
						merged[k] = v
					}
					for k, v := range extra {
						merged[k] = v
					}
					next = append(next, merged)
					if len(next) >= maxRows {
						break
					}
				}
			}
			rows = next
		}
		return rows
	case []any:
		allObjects := len(typed) > 0
		for _, item := range typed {
			if _, ok := item.(map[string]any); !ok {
				allObjects = false
				break
			}
		}
		if allObjects {
			var rows []map[string]any
			for _, item := range typed {
				rows = append(rows, expand(item, prefix+"[]")...)
				if len(rows) >= maxRows {
					return rows[:maxRows]
				}
			}
			return rows
		}
	}
	if prefix == "" {
		prefix = "value"
	}
	return []map[string]any{{prefix: value}}
}

func readingTime(row map[string]any, fallback time.Time) time.Time {
	var keys []string
	for key := range row {
		parts := strings.Split(key, ".")
		if strings.EqualFold(parts[len(parts)-1], "timestamp") {
			keys = append(keys, key)
		}
	}
	depth := func(k string) int { return strings.Count(k, ".") + strings.Count(k, "[]") }
	sort.SliceStable(keys, func(i, j int) bool { return depth(keys[i]) > depth(keys[j]) })
	for _, key := range keys {
		if text, ok := row[key].(string); ok {
			if parsed, err := time.Parse(time.RFC3339Nano, text); err == nil {
				return parsed
			}
		}
	}
	return fallback
}

func expandReadings(payload any, received time.Time) []reading {
	if _, ok := payload.(map[string]any); !ok {
		return []reading{{At: received, Values: map[string]any{"value": payload}}}
	}
	rows := expand(payload, "")
	out := make([]reading, 0, len(rows))
	for _, row := range rows {
		out = append(out, reading{At: readingTime(row, received), Values: row})
	}
	sort.SliceStable(out, func(i, j int) bool { return out[i].At.Before(out[j].At) })
	return out
}

func round(value float64, places int) float64 {
	factor := math.Pow(10, float64(places))
	return math.Round(value*factor) / factor
}

func scoreReading(params modelParams, values map[string]any) scoreResult {
	var squares []float64
	var contributions []contribution
	for _, stat := range params.Variables {
		raw, ok := values[stat.Name].(float64)
		if !ok || math.IsNaN(raw) || math.IsInf(raw, 0) {
			continue
		}
		z := (raw - stat.Mean) / stat.Std
		squares = append(squares, z*z)
		contributions = append(contributions, contribution{Variable: stat.Name, Z: round(z, 3), Value: raw})
	}
	if len(squares) == 0 {
		return scoreResult{Contributions: []contribution{}}
	}
	sum := 0.0
	for _, s := range squares {
		sum += s
	}
	value := math.Sqrt(sum / float64(len(squares)))
	sort.SliceStable(contributions, func(i, j int) bool {
		return math.Abs(contributions[i].Z) > math.Abs(contributions[j].Z)
	})
	rounded := round(value, 4)
	return scoreResult{Score: &rounded, Anomaly: value >= params.Threshold, Contributions: contributions}
}
