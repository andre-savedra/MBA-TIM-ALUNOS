package main

// Aplicação edge do detector de anomalias do CMMS-SENAI.
//
// Lê config.json ao lado do executável, escuta o broker MQTT local, aplica o
// motor rms-z-v1 e, ao confirmar N leituras anômalas seguidas, abre uma ordem
// de manutenção via HTTPS no CMMS (com chave de API). Sobe um painel local em
// 127.0.0.1 para acompanhar tudo.

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"io"
	"log"
	"net"
	"net/http"
	"net/url"
	"os"
	"os/exec"
	"os/signal"
	"path/filepath"
	"runtime"
	"sort"
	"strings"
	"sync"
	"syscall"
	"time"
)

const (
	defaultPanelPort       = 8765
	maxPanelReadings       = 120
	maxPanelEpisodes       = 100
	heartbeatInterval      = 10 * time.Second
	anomalyRetryInterval   = 10 * time.Second
	configSavePermissions  = 0o600
	maxResponseSnippetSize = 240
)

var cmmsHTTPClient = &http.Client{Timeout: 12 * time.Second}

// ---------------------------------------------------------------------------
// config.json
// ---------------------------------------------------------------------------

// DetectorModel é o bloco "model" gravado pelo backend.
type DetectorModel struct {
	Method        string          `json:"method"`
	Threshold     float64         `json:"threshold"`
	Stats         map[string]Stat `json:"stats"`
	Persistence   int             `json:"persistence"`
	MaxGapMinutes int             `json:"max_gap_minutes"`
}

// Config é o config.json gerado pelo backend. Campos desconhecidos são
// preservados na gravação para não quebrar contratos futuros.
type Config struct {
	CMMSBaseURL   string                     `json:"cmms_base_url"`
	APIKey        string                     `json:"api_key"`
	ModelID       string                     `json:"model_id"`
	ModelName     string                     `json:"model_name"`
	AssetName     string                     `json:"asset_name"`
	AssetCode     string                     `json:"asset_code"`
	BrokerURL     string                     `json:"broker_url"`
	Topic         string                     `json:"topic"`
	Username      string                     `json:"username"`
	Password      string                     `json:"password"`
	Persistence   int                        `json:"persistence"`
	MaxGapMinutes int                        `json:"max_gap_minutes"`
	PanelPort     int                        `json:"panel_port"`
	Model         DetectorModel              `json:"model"`
	Extra         map[string]json.RawMessage `json:"-"`
}

var knownConfigKeys = []string{
	"cmms_base_url", "api_key", "model_id", "model_name", "asset_name",
	"asset_code", "broker_url", "topic", "username", "password",
	"persistence", "max_gap_minutes", "panel_port", "model",
}

func (c *Config) UnmarshalJSON(data []byte) error {
	type plain Config
	var parsed plain
	if err := json.Unmarshal(data, &parsed); err != nil {
		return err
	}
	var all map[string]json.RawMessage
	if err := json.Unmarshal(data, &all); err != nil {
		return err
	}
	for _, key := range knownConfigKeys {
		delete(all, key)
	}
	*c = Config(parsed)
	c.Extra = all
	return nil
}

func (c Config) MarshalJSON() ([]byte, error) {
	type plain Config
	raw, err := json.Marshal(plain(c))
	if err != nil {
		return nil, err
	}
	var merged map[string]json.RawMessage
	if err := json.Unmarshal(raw, &merged); err != nil {
		return nil, err
	}
	for key, value := range c.Extra {
		if _, exists := merged[key]; !exists {
			merged[key] = value
		}
	}
	return json.MarshalIndent(merged, "", "  ")
}

// applyDefaults usa o topo do config com fallback para dentro de "model".
func (c *Config) applyDefaults() {
	if c.PanelPort <= 0 || c.PanelPort > 65535 {
		c.PanelPort = defaultPanelPort
	}
	if c.Persistence <= 0 {
		c.Persistence = c.Model.Persistence
	}
	if c.Persistence <= 0 {
		c.Persistence = 3
	}
	if c.MaxGapMinutes <= 0 {
		c.MaxGapMinutes = c.Model.MaxGapMinutes
	}
	if c.MaxGapMinutes <= 0 {
		c.MaxGapMinutes = 30
	}
	if c.Model.Persistence <= 0 {
		c.Model.Persistence = c.Persistence
	}
	if c.Model.MaxGapMinutes <= 0 {
		c.Model.MaxGapMinutes = c.MaxGapMinutes
	}
	if c.Model.Stats == nil {
		c.Model.Stats = map[string]Stat{}
	}
	if c.Model.Method == "" {
		c.Model.Method = methodName
	}
	if c.BrokerURL != "" {
		c.BrokerURL = strings.TrimSpace(c.BrokerURL)
	}
	if c.CMMSBaseURL != "" {
		c.CMMSBaseURL = strings.TrimSpace(c.CMMSBaseURL)
	}
	if c.Topic != "" {
		c.Topic = strings.TrimSpace(c.Topic)
	}
}

func validateConfig(config Config) error {
	if _, err := parseBrokerURL(config.BrokerURL); err != nil {
		return fmt.Errorf("broker_url: %w", err)
	}
	if strings.TrimSpace(config.Topic) == "" {
		return errors.New("topic é obrigatório")
	}
	parsed, err := url.Parse(config.CMMSBaseURL)
	if err != nil || parsed.Host == "" || (parsed.Scheme != "http" && parsed.Scheme != "https") {
		return errors.New("cmms_base_url deve ser uma URL http:// ou https:// válida")
	}
	return nil
}

func loadConfig(path string) (Config, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return Config{}, fmt.Errorf(
			"não foi possível ler %s: %w (o pacote do CMMS deve trazer o config.json ao lado do executável)",
			path, err,
		)
	}
	var config Config
	if err := json.Unmarshal(data, &config); err != nil {
		return Config{}, fmt.Errorf("config.json inválido: %w", err)
	}
	config.applyDefaults()
	if err := validateConfig(config); err != nil {
		return Config{}, fmt.Errorf("config.json inválido: %w", err)
	}
	return config, nil
}

func saveConfig(path string, config Config) error {
	data, err := json.MarshalIndent(config, "", "  ")
	if err != nil {
		return err
	}
	data = append(data, '\n')
	directory := filepath.Dir(path)
	if err := os.MkdirAll(directory, 0o755); err != nil {
		return err
	}
	temporary, err := os.CreateTemp(directory, ".config-*.json")
	if err != nil {
		return err
	}
	temporaryName := temporary.Name()
	defer os.Remove(temporaryName)
	if err := temporary.Chmod(configSavePermissions); err != nil && runtime.GOOS != "windows" {
		temporary.Close()
		return err
	}
	if _, err := temporary.Write(data); err != nil {
		temporary.Close()
		return err
	}
	if err := temporary.Sync(); err != nil {
		temporary.Close()
		return err
	}
	if err := temporary.Close(); err != nil {
		return err
	}
	return os.Rename(temporaryName, path)
}

// ---------------------------------------------------------------------------
// Estado do painel
// ---------------------------------------------------------------------------

type scorePoint struct {
	T     string   `json:"t"`
	Score *float64 `json:"score"`
}

// Episode é uma ordem de manutenção aberta (ou pendente de envio).
type Episode struct {
	ID          string  `json:"-"`
	ReadingAt   string  `json:"reading_at"`
	Score       float64 `json:"score"`
	OrderNumber any     `json:"order_number"`
	CreatedAt   string  `json:"created_at"`
}

type heartbeatRequest struct {
	Connected bool     `json:"connected"`
	BrokerURL string   `json:"broker_url"`
	Topic     string   `json:"topic"`
	Messages  int64    `json:"messages"`
	LastScore *float64 `json:"last_score"`
	Hostname  string   `json:"hostname"`
	Status    string   `json:"status"`
}

type anomalyRequest struct {
	ReadingAt     string         `json:"reading_at"`
	Score         float64        `json:"score"`
	Threshold     float64        `json:"threshold"`
	Contributions []Contribution `json:"contributions"`
	Hostname      string         `json:"hostname"`
	Consecutive   int            `json:"consecutive"`
}

type pendingAnomaly struct {
	EpisodeID string
	Request   anomalyRequest
}

// App concentra o estado em memória e a orquestração do edge.
type App struct {
	configPath string
	hostname   string
	panelPort  int

	rootCtx context.Context

	configMu sync.RWMutex
	config   Config

	mu            sync.Mutex
	sequence      SequenceState
	messages      int64
	lastMessageAt *time.Time
	lastScore     *float64
	lastScoreAt   *time.Time
	verdict       string
	consecutive   int
	contributions []Contribution
	readings      []scorePoint
	episodes      []Episode
	episodeSeq    int64

	brokerConnected bool
	brokerError     string
	brokerLastOKAt  *time.Time
	mqttGeneration  int
	mqttCancel      context.CancelFunc
	brokerMu        sync.Mutex

	cmmsOnline         bool
	cmmsLastOKAt       *time.Time
	cmmsLastResponse   string
	cmmsLastResponseAt *time.Time

	queueMu     sync.Mutex
	pending     []pendingAnomaly
	anomalyWake chan struct{}
}

func newApp(configPath string, config Config) *App {
	hostname, err := os.Hostname()
	if err != nil || strings.TrimSpace(hostname) == "" {
		hostname = "edge-" + runtime.GOOS
	}
	return &App{
		configPath:       configPath,
		hostname:         hostname,
		panelPort:        config.PanelPort,
		config:           config,
		contributions:    []Contribution{},
		readings:         []scorePoint{},
		episodes:         []Episode{},
		verdict:          "sem dados",
		cmmsLastResponse: "aguardando",
		anomalyWake:      make(chan struct{}, 1),
	}
}

func (a *App) configSnapshot() Config {
	a.configMu.RLock()
	defer a.configMu.RUnlock()
	return a.config
}

func (a *App) setPanelPort(port int) { a.panelPort = port }

// start sobe broker, heartbeat e reenvio de anomalias.
func (a *App) start(ctx context.Context) {
	a.rootCtx = ctx
	a.restartBroker()
	go a.heartbeatLoop(ctx)
	go a.anomalyLoop(ctx)
}

// ---------------------------------------------------------------------------
// Broker MQTT
// ---------------------------------------------------------------------------

func (a *App) restartBroker() {
	a.brokerMu.Lock()
	defer a.brokerMu.Unlock()

	config := a.configSnapshot()
	a.mu.Lock()
	a.mqttGeneration++
	generation := a.mqttGeneration
	cancel := a.mqttCancel
	a.mqttCancel = nil
	a.brokerConnected = false
	a.brokerError = "conectando"
	a.mu.Unlock()
	if cancel != nil {
		cancel()
	}

	if config.BrokerURL == "" || config.Topic == "" {
		a.mu.Lock()
		a.brokerError = "broker_url/topic não configurados"
		a.mu.Unlock()
		return
	}

	child, childCancel := context.WithCancel(a.rootCtx)
	a.mu.Lock()
	if a.mqttGeneration != generation {
		a.mu.Unlock()
		childCancel()
		return
	}
	a.mqttCancel = childCancel
	a.mu.Unlock()

	client := newMQTTClient(mqttConfig{
		BrokerURL: config.BrokerURL,
		Topic:     config.Topic,
		Username:  config.Username,
		Password:  config.Password,
		OnMessage: a.handleMessage,
		OnState: func(connected bool, err error) {
			a.applyBrokerState(generation, connected, err)
		},
	})
	log.Printf("broker: conectando em %s (tópico %s)", config.BrokerURL, config.Topic)
	go client.Run(child)
}

func (a *App) applyBrokerState(generation int, connected bool, err error) {
	a.mu.Lock()
	defer a.mu.Unlock()
	if generation != a.mqttGeneration {
		return
	}
	a.brokerConnected = connected
	if connected {
		now := time.Now().UTC()
		a.brokerLastOKAt = &now
		a.brokerError = ""
		log.Printf("broker: conectado")
		return
	}
	if err != nil {
		a.brokerError = err.Error()
	}
}

// handleMessage expande o payload, calcula scores e aplica a sequência.
func (a *App) handleMessage(topic string, payload []byte) {
	receivedAt := time.Now().UTC()
	a.mu.Lock()
	a.messages++
	a.lastMessageAt = &receivedAt
	a.mu.Unlock()

	var decoded any
	if err := json.Unmarshal(payload, &decoded); err != nil {
		log.Printf("mensagem em %s ignorada: JSON inválido: %v", topic, err)
		return
	}

	config := a.configSnapshot()
	readings := expandReadings(decoded, receivedAt)
	sort.SliceStable(readings, func(i, j int) bool {
		return readings[i].T.Before(readings[j].T)
	})

	for _, reading := range readings {
		values := numericValues(reading.V)
		score, hasScore, contributions := computeScore(values, config.Model.Stats)
		var scorePointer *float64
		if hasScore {
			value := score
			scorePointer = &value
		}

		var pending *pendingAnomaly
		a.mu.Lock()
		step := sequenceStep(
			a.sequence,
			scorePointer,
			config.Model.Threshold,
			reading.T,
			config.Persistence,
			config.MaxGapMinutes,
		)
		if step.Ignored {
			a.mu.Unlock()
			continue
		}
		a.sequence = step.State
		a.consecutive = step.State.Consecutive
		a.contributions = contributions
		if hasScore {
			a.lastScore = scorePointer
			moment := reading.T
			a.lastScoreAt = &moment
			if step.Anomaly {
				a.verdict = "anomalia"
			} else {
				a.verdict = "ok"
			}
		}
		point := scorePoint{T: formatISO(reading.T), Score: scorePointer}
		a.readings = append(a.readings, point)
		if len(a.readings) > maxPanelReadings {
			a.readings = a.readings[len(a.readings)-maxPanelReadings:]
		}
		if step.Episode {
			a.episodeSeq++
			episodeID := fmt.Sprintf("ep-%d", a.episodeSeq)
			a.episodes = append(a.episodes, Episode{
				ID:        episodeID,
				ReadingAt: formatISO(reading.T),
				Score:     score,
				CreatedAt: formatISO(time.Now().UTC()),
			})
			if len(a.episodes) > maxPanelEpisodes {
				a.episodes = a.episodes[len(a.episodes)-maxPanelEpisodes:]
			}
			request := anomalyRequest{
				ReadingAt:     formatISO(reading.T),
				Score:         score,
				Threshold:     config.Model.Threshold,
				Contributions: contributions,
				Hostname:      a.hostname,
				Consecutive:   step.State.Consecutive,
			}
			pending = &pendingAnomaly{EpisodeID: episodeID, Request: request}
		}
		a.mu.Unlock()

		if pending != nil {
			log.Printf(
				"episódio: score %.4f >= limiar %.4f (%d leituras seguidas)",
				score, config.Model.Threshold, step.State.Consecutive,
			)
			a.enqueueAnomaly(*pending)
		}
	}
}

// ---------------------------------------------------------------------------
// CMMS (heartbeat + ordens)
// ---------------------------------------------------------------------------

func (a *App) heartbeatLoop(ctx context.Context) {
	ticker := time.NewTicker(heartbeatInterval)
	defer ticker.Stop()
	a.sendHeartbeat(ctx)
	for {
		select {
		case <-ctx.Done():
			return
		case <-ticker.C:
			a.sendHeartbeat(ctx)
		}
	}
}

func (a *App) heartbeatPayload() heartbeatRequest {
	config := a.configSnapshot()
	a.mu.Lock()
	defer a.mu.Unlock()
	status := "conectando"
	if a.brokerConnected {
		status = "ok"
		if a.lastScore != nil && *a.lastScore >= config.Model.Threshold {
			status = "anomalia"
		}
	}
	var lastScore *float64
	if a.lastScore != nil {
		value := *a.lastScore
		lastScore = &value
	}
	return heartbeatRequest{
		Connected: a.brokerConnected,
		BrokerURL: config.BrokerURL,
		Topic:     config.Topic,
		Messages:  a.messages,
		LastScore: lastScore,
		Hostname:  a.hostname,
		Status:    status,
	}
}

func (a *App) sendHeartbeat(ctx context.Context) {
	config := a.configSnapshot()
	payload := a.heartbeatPayload()
	code, body, err := postJSON(
		ctx,
		config.CMMSBaseURL,
		"/api/v1/ml/edge/heartbeat/",
		config.APIKey,
		payload,
	)
	if err != nil {
		a.recordCMMS(false, describeResponse(code, body, err))
		log.Printf("heartbeat CMMS falhou: %v", err)
		return
	}
	a.recordCMMS(true, describeResponse(code, body, nil))
}

func (a *App) enqueueAnomaly(item pendingAnomaly) {
	a.queueMu.Lock()
	a.pending = append(a.pending, item)
	a.queueMu.Unlock()
	select {
	case a.anomalyWake <- struct{}{}:
	default:
	}
}

func (a *App) anomalyLoop(ctx context.Context) {
	ticker := time.NewTicker(anomalyRetryInterval)
	defer ticker.Stop()
	a.flushAnomalies(ctx)
	for {
		select {
		case <-ctx.Done():
			return
		case <-a.anomalyWake:
			a.flushAnomalies(ctx)
		case <-ticker.C:
			a.flushAnomalies(ctx)
		}
	}
}

// flushAnomalies tenta enviar cada ordem pendente; as que falharem continuam
// na fila e são reenviadas a cada 10 s.
func (a *App) flushAnomalies(ctx context.Context) {
	a.queueMu.Lock()
	pending := make([]pendingAnomaly, len(a.pending))
	copy(pending, a.pending)
	a.queueMu.Unlock()
	if len(pending) == 0 {
		return
	}

	config := a.configSnapshot()
	type deliveredOrder struct {
		episodeID string
		number    any
	}
	delivered := make([]deliveredOrder, 0, len(pending))
	for _, item := range pending {
		code, body, err := postJSON(
			ctx,
			config.CMMSBaseURL,
			"/api/v1/ml/edge/anomaly/",
			config.APIKey,
			item.Request,
		)
		if err != nil {
			a.recordCMMS(false, describeResponse(code, body, err))
			log.Printf("envio da anomalia %s falhou (nova tentativa em 10 s): %v", item.EpisodeID, err)
			continue
		}
		number, _ := extractOrderNumber(body)
		delivered = append(delivered, deliveredOrder{episodeID: item.EpisodeID, number: number})
		response := describeResponse(code, body, nil)
		if number != nil {
			response = fmt.Sprintf("%s · ordem %v", response, number)
		}
		a.recordCMMS(true, response)
		log.Printf("ordem de manutenção criada no CMMS: %v", number)
	}
	if len(delivered) == 0 {
		return
	}

	a.queueMu.Lock()
	remaining := a.pending[:0]
	for _, item := range a.pending {
		matched := false
		for _, result := range delivered {
			if result.episodeID == item.EpisodeID {
				matched = true
				break
			}
		}
		if !matched {
			remaining = append(remaining, item)
		}
	}
	a.pending = remaining
	a.queueMu.Unlock()

	for _, result := range delivered {
		a.setEpisodeOrder(result.episodeID, result.number)
	}
}

func (a *App) setEpisodeOrder(episodeID string, number any) {
	a.mu.Lock()
	defer a.mu.Unlock()
	for index := range a.episodes {
		if a.episodes[index].ID == episodeID {
			if a.episodes[index].OrderNumber == nil {
				a.episodes[index].OrderNumber = number
			}
			return
		}
	}
}

func (a *App) recordCMMS(online bool, response string) {
	now := time.Now().UTC()
	a.mu.Lock()
	defer a.mu.Unlock()
	a.cmmsOnline = online
	a.cmmsLastResponse = response
	a.cmmsLastResponseAt = &now
	if online {
		a.cmmsLastOKAt = &now
	}
}

func describeResponse(code int, body []byte, err error) string {
	snippet := strings.TrimSpace(string(body))
	if len(snippet) > maxResponseSnippetSize {
		snippet = snippet[:maxResponseSnippetSize] + "…"
	}
	if err != nil {
		if code > 0 {
			if snippet != "" {
				return fmt.Sprintf("HTTP %d · %s", code, snippet)
			}
			return fmt.Sprintf("HTTP %d", code)
		}
		return err.Error()
	}
	return fmt.Sprintf("HTTP %d", code)
}

func postJSON(
	ctx context.Context,
	baseURL, path, apiKey string,
	payload any,
) (int, []byte, error) {
	if strings.TrimSpace(baseURL) == "" {
		return 0, nil, errors.New("cmms_base_url não configurada")
	}
	if strings.TrimSpace(apiKey) == "" {
		return 0, nil, errors.New("api_key não configurada")
	}
	body, err := json.Marshal(payload)
	if err != nil {
		return 0, nil, err
	}
	endpoint := strings.TrimRight(baseURL, "/") + path
	request, err := http.NewRequestWithContext(ctx, http.MethodPost, endpoint, bytes.NewReader(body))
	if err != nil {
		return 0, nil, err
	}
	request.Header.Set("Content-Type", "application/json")
	request.Header.Set("X-API-Key", apiKey)
	request.Header.Set("User-Agent", "cmms-edge/"+methodName)

	response, err := cmmsHTTPClient.Do(request)
	if err != nil {
		return 0, nil, err
	}
	defer response.Body.Close()
	data, readErr := io.ReadAll(io.LimitReader(response.Body, 64*1024))
	if readErr != nil {
		data = nil
	}
	if response.StatusCode < 200 || response.StatusCode >= 300 {
		return response.StatusCode, data, fmt.Errorf(
			"CMMS respondeu HTTP %d: %s",
			response.StatusCode,
			strings.TrimSpace(string(data)),
		)
	}
	return response.StatusCode, data, nil
}

// extractOrderNumber aceita {"order":{"number":...}}, {"order":...} e o
// envelope {"event":{"order":...}} devolvido pela API.
func extractOrderNumber(body []byte) (any, bool) {
	var decoded map[string]any
	if err := json.Unmarshal(body, &decoded); err != nil {
		return nil, false
	}
	if event, ok := decoded["event"].(map[string]any); ok {
		if number, ok := orderValue(event); ok {
			return number, true
		}
	}
	return orderValue(decoded)
}

func orderValue(container map[string]any) (any, bool) {
	order, present := container["order"]
	if !present || order == nil {
		return nil, false
	}
	switch typed := order.(type) {
	case map[string]any:
		number, exists := typed["number"]
		if !exists || number == nil {
			return nil, false
		}
		return number, true
	case string:
		if typed == "" {
			return nil, false
		}
		return typed, true
	case float64:
		return typed, true
	}
	return nil, false
}

// ---------------------------------------------------------------------------
// Configuração vinda do painel
// ---------------------------------------------------------------------------

// handleConfigPatch aplica apenas os campos editáveis do painel, preservando
// chave de API, modelo e metadados gravados pelo backend.
func (a *App) handleConfigPatch(raw []byte) (Config, error) {
	var patch map[string]json.RawMessage
	if err := json.Unmarshal(raw, &patch); err != nil {
		return Config{}, fmt.Errorf("JSON inválido: %w", err)
	}
	next := a.configSnapshot()
	decodeField := func(name string, target *string) error {
		value, present := patch[name]
		if !present {
			return nil
		}
		var text string
		if err := json.Unmarshal(value, &text); err != nil {
			return fmt.Errorf("%s deve ser texto", name)
		}
		*target = text
		return nil
	}
	if err := decodeField("broker_url", &next.BrokerURL); err != nil {
		return Config{}, err
	}
	if err := decodeField("topic", &next.Topic); err != nil {
		return Config{}, err
	}
	if err := decodeField("username", &next.Username); err != nil {
		return Config{}, err
	}
	if err := decodeField("password", &next.Password); err != nil {
		return Config{}, err
	}
	if err := decodeField("cmms_base_url", &next.CMMSBaseURL); err != nil {
		return Config{}, err
	}
	next.applyDefaults()
	if err := validateConfig(next); err != nil {
		return Config{}, err
	}
	return next, nil
}

func (a *App) applyConfig(next Config) error {
	if err := saveConfig(a.configPath, next); err != nil {
		return err
	}
	a.configMu.Lock()
	a.config = next
	a.configMu.Unlock()
	a.restartBroker()
	return nil
}

// ---------------------------------------------------------------------------
// Bootstrap
// ---------------------------------------------------------------------------

func listenPanel(preferred int) (net.Listener, int, error) {
	if preferred <= 0 {
		preferred = defaultPanelPort
	}
	var lastErr error
	for offset := 0; offset <= 10; offset++ {
		port := preferred + offset
		if port > 65535 {
			break
		}
		listener, err := net.Listen("tcp", fmt.Sprintf("127.0.0.1:%d", port))
		if err == nil {
			return listener, port, nil
		}
		lastErr = err
		log.Printf("painel: porta %d ocupada, tentando %d", port, port+1)
	}
	return nil, 0, fmt.Errorf("nenhuma porta livre entre %d e %d: %w", preferred, preferred+10, lastErr)
}

func openPanelBrowser(address string) {
	var command *exec.Cmd
	switch runtime.GOOS {
	case "windows":
		command = exec.Command("cmd", "/c", "start", "", address)
	case "darwin":
		command = exec.Command("open", address)
	default:
		command = exec.Command("xdg-open", address)
	}
	command.Stdout = nil
	command.Stderr = nil
	if err := command.Start(); err != nil {
		return // falha silenciosa: o usuário abre a URL manualmente
	}
	_ = command.Process.Release()
}

func main() {
	configPath := flag.String("config", "", "caminho do config.json (padrão: ao lado do executável)")
	noBrowser := flag.Bool("no-browser", false, "não abre o navegador automaticamente")
	flag.Parse()

	resolvedPath := *configPath
	if resolvedPath == "" {
		executable, err := os.Executable()
		if err == nil {
			resolvedPath = filepath.Join(filepath.Dir(executable), "config.json")
		} else {
			resolvedPath = "config.json"
		}
	}
	resolvedPath, err := filepath.Abs(resolvedPath)
	if err != nil {
		log.Fatalf("config: %v", err)
	}

	config, err := loadConfig(resolvedPath)
	if err != nil {
		log.Fatalf("%v", err)
	}

	listener, panelPort, err := listenPanel(config.PanelPort)
	if err != nil {
		log.Fatalf("painel: %v", err)
	}
	address := fmt.Sprintf("http://127.0.0.1:%d", panelPort)

	app := newApp(resolvedPath, config)
	app.setPanelPort(panelPort)

	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()

	app.start(ctx)
	server := &http.Server{
		Handler:           app.routes(),
		ReadHeaderTimeout: 5 * time.Second,
	}
	go func() {
		<-ctx.Done()
		shutdownContext, cancel := context.WithTimeout(context.Background(), 3*time.Second)
		defer cancel()
		_ = server.Shutdown(shutdownContext)
	}()

	log.Printf(
		"CMMS edge iniciado · modelo %q · ativo %q · painel %s",
		config.ModelName, config.AssetName, address,
	)
	if !*noBrowser {
		openPanelBrowser(address)
	}
	if err := server.Serve(listener); err != nil && !errors.Is(err, http.ErrServerClosed) {
		log.Printf("painel encerrado com erro: %v", err)
	}

	app.mu.Lock()
	if app.mqttCancel != nil {
		app.mqttCancel()
	}
	app.mu.Unlock()
	log.Print("CMMS edge encerrado")
}
