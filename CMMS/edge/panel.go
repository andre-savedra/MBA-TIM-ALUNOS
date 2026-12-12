package main

// Painel HTTP local (somente 127.0.0.1). O HTML é embutido no executável.

import (
	_ "embed"
	"encoding/json"
	"io"
	"log"
	"mime"
	"net/http"
	"time"
)

//go:embed web/index.html
var panelHTML []byte

type statusResponse struct {
	ModelName   string  `json:"model_name"`
	ModelID     string  `json:"model_id,omitempty"`
	AssetName   string  `json:"asset_name"`
	AssetCode   string  `json:"asset_code,omitempty"`
	Threshold   float64 `json:"threshold"`
	Persistence int     `json:"persistence"`
	Hostname    string  `json:"hostname,omitempty"`
	PanelPort   int     `json:"panel_port,omitempty"`

	BrokerURL       string `json:"broker_url"`
	Topic           string `json:"topic"`
	BrokerConnected bool   `json:"broker_connected"`
	BrokerError     string `json:"broker_error,omitempty"`
	Username        string `json:"username,omitempty"`
	HasPassword     bool   `json:"has_password"`

	Messages      int64    `json:"messages"`
	LastMessageAt *string  `json:"last_message_at"`
	LastScore     *float64 `json:"last_score"`
	LastScoreAt   *string  `json:"last_score_at,omitempty"`
	Verdict       string   `json:"verdict"`
	Consecutive   int      `json:"consecutive"`

	CMMSBaseURL        string  `json:"cmms_base_url"`
	CMMSOnline         bool    `json:"cmms_online"`
	CMMSLastOKAt       *string `json:"cmms_last_ok_at"`
	CMMSLastResponse   string  `json:"cmms_last_response,omitempty"`
	CMMSLastResponseAt *string `json:"cmms_last_response_at,omitempty"`

	Readings      []scorePoint   `json:"readings"`
	Contributions []Contribution `json:"contributions"`
	Episodes      []Episode      `json:"episodes"`
}

func timePointer(moment *time.Time) *string {
	if moment == nil {
		return nil
	}
	formatted := formatISO(*moment)
	return &formatted
}

func (a *App) status() statusResponse {
	config := a.configSnapshot()
	a.mu.Lock()
	defer a.mu.Unlock()

	readings := make([]scorePoint, len(a.readings))
	copy(readings, a.readings)
	contributions := make([]Contribution, len(a.contributions))
	copy(contributions, a.contributions)
	episodes := make([]Episode, len(a.episodes))
	copy(episodes, a.episodes)

	var lastScore *float64
	if a.lastScore != nil {
		value := *a.lastScore
		lastScore = &value
	}
	verdict := a.verdict
	if verdict == "" {
		verdict = "sem dados"
	}

	return statusResponse{
		ModelName:          config.ModelName,
		ModelID:            config.ModelID,
		AssetName:          config.AssetName,
		AssetCode:          config.AssetCode,
		Threshold:          config.Model.Threshold,
		Persistence:        config.Persistence,
		Hostname:           a.hostname,
		PanelPort:          a.panelPort,
		BrokerURL:          config.BrokerURL,
		Topic:              config.Topic,
		BrokerConnected:    a.brokerConnected,
		BrokerError:        a.brokerError,
		Username:           config.Username,
		HasPassword:        config.Password != "",
		Messages:           a.messages,
		LastMessageAt:      timePointer(a.lastMessageAt),
		LastScore:          lastScore,
		LastScoreAt:        timePointer(a.lastScoreAt),
		Verdict:            verdict,
		Consecutive:        a.consecutive,
		CMMSBaseURL:        config.CMMSBaseURL,
		CMMSOnline:         a.cmmsOnline,
		CMMSLastOKAt:       timePointer(a.cmmsLastOKAt),
		CMMSLastResponse:   a.cmmsLastResponse,
		CMMSLastResponseAt: timePointer(a.cmmsLastResponseAt),
		Readings:           readings,
		Contributions:      contributions,
		Episodes:           episodes,
	}
}

func (a *App) routes() http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("/", a.handleIndex)
	mux.HandleFunc("/api/status", a.handleStatus)
	mux.HandleFunc("/api/config", a.handleConfig)
	return http.HandlerFunc(func(writer http.ResponseWriter, request *http.Request) {
		writer.Header().Set("X-Content-Type-Options", "nosniff")
		writer.Header().Set("Referrer-Policy", "no-referrer")
		writer.Header().Set(
			"Content-Security-Policy",
			"default-src 'self'; style-src 'self' 'unsafe-inline'; "+
				"script-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'",
		)
		mux.ServeHTTP(writer, request)
	})
}

func (a *App) handleIndex(writer http.ResponseWriter, request *http.Request) {
	if request.URL.Path != "/" {
		http.NotFound(writer, request)
		return
	}
	if request.Method != http.MethodGet && request.Method != http.MethodHead {
		writer.Header().Set("Allow", "GET, HEAD")
		http.Error(writer, "método não permitido", http.StatusMethodNotAllowed)
		return
	}
	writer.Header().Set("Content-Type", "text/html; charset=utf-8")
	writer.Header().Set("Cache-Control", "no-store")
	writer.WriteHeader(http.StatusOK)
	if request.Method == http.MethodHead {
		return
	}
	_, _ = writer.Write(panelHTML)
}

func (a *App) handleStatus(writer http.ResponseWriter, request *http.Request) {
	if request.Method != http.MethodGet && request.Method != http.MethodHead {
		writer.Header().Set("Allow", "GET, HEAD")
		http.Error(writer, "método não permitido", http.StatusMethodNotAllowed)
		return
	}
	writer.Header().Set("Content-Type", "application/json; charset=utf-8")
	writer.Header().Set("Cache-Control", "no-store")
	if request.Method == http.MethodHead {
		writer.WriteHeader(http.StatusOK)
		return
	}
	if err := json.NewEncoder(writer).Encode(a.status()); err != nil {
		log.Printf("painel: erro ao serializar /api/status: %v", err)
	}
}

func writeJSON(writer http.ResponseWriter, status int, payload any) {
	writer.Header().Set("Content-Type", "application/json; charset=utf-8")
	writer.Header().Set("Cache-Control", "no-store")
	writer.WriteHeader(status)
	_ = json.NewEncoder(writer).Encode(payload)
}

func (a *App) handleConfig(writer http.ResponseWriter, request *http.Request) {
	if request.Method != http.MethodPost {
		writer.Header().Set("Allow", "POST")
		writeJSON(writer, http.StatusMethodNotAllowed, map[string]any{
			"ok":    false,
			"error": "use POST",
		})
		return
	}
	mediaType, _, err := mime.ParseMediaType(request.Header.Get("Content-Type"))
	if err != nil || mediaType != "application/json" {
		writeJSON(writer, http.StatusUnsupportedMediaType, map[string]any{
			"ok":    false,
			"error": "Content-Type deve ser application/json",
		})
		return
	}
	body, err := io.ReadAll(http.MaxBytesReader(writer, request.Body, 1<<20))
	if err != nil {
		writeJSON(writer, http.StatusBadRequest, map[string]any{
			"ok":    false,
			"error": "não foi possível ler o corpo: " + err.Error(),
		})
		return
	}
	next, err := a.handleConfigPatch(body)
	if err != nil {
		writeJSON(writer, http.StatusBadRequest, map[string]any{
			"ok":    false,
			"error": err.Error(),
		})
		return
	}
	if err := a.applyConfig(next); err != nil {
		writeJSON(writer, http.StatusInternalServerError, map[string]any{
			"ok":    false,
			"error": "não foi possível gravar config.json: " + err.Error(),
		})
		return
	}
	log.Printf("configuração atualizada pelo painel (broker %s, tópico %s)", next.BrokerURL, next.Topic)
	writeJSON(writer, http.StatusOK, map[string]any{
		"ok":            true,
		"broker_url":    next.BrokerURL,
		"topic":         next.Topic,
		"cmms_base_url": next.CMMSBaseURL,
		"message":       "Configuração salva. Reconectando ao broker.",
	})
}
