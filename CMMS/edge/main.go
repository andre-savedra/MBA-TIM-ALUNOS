package main

// CMMS Edge Detector: escuta o Mosquitto local, roda o modelo treinado no CMMS
// e abre a ordem de manutenção no CMMS quando detecta um episódio de anomalia.

import (
	"bytes"
	"embed"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"io"
	"log"
	"net"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strings"
	"sync"
	"time"
)

//go:embed ui.html
var uiFiles embed.FS

var version = "dev"

type config struct {
	CmmsURL       string      `json:"cmms_url"`
	APIKey        string      `json:"api_key"`
	ModelID       string      `json:"model_id"`
	ModelName     string      `json:"model_name"`
	AssetName     string      `json:"asset_name"`
	AssetCode     string      `json:"asset_code"`
	BrokerURL     string      `json:"broker_url"`
	BrokerUser    string      `json:"broker_user,omitempty"`
	BrokerPass    string      `json:"broker_password,omitempty"`
	Topic         string      `json:"topic"`
	Persistence   int         `json:"persistence"`
	MaxGapMinutes int         `json:"max_gap_minutes"`
	Params        modelParams `json:"params"`
	UIPort        int         `json:"ui_port"`
}

type point struct {
	At      time.Time `json:"t"`
	Score   float64   `json:"score"`
	Anomaly bool      `json:"anomaly"`
}

type episode struct {
	At          time.Time      `json:"t"`
	Score       float64        `json:"score"`
	Contrib     []contribution `json:"contributions"`
	Sent        bool           `json:"sent"`
	OrderNumber *int           `json:"order_number"`
	NewOrder    bool           `json:"order_created"`
	Error       string         `json:"error"`
}

type app struct {
	mu         sync.Mutex
	cfg        config
	configPath string
	reconnect  chan struct{}

	brokerConnected bool
	brokerError     string
	brokerSince     time.Time
	messages        int
	readings        int
	lastMessageAt   time.Time

	lastReadingAt time.Time
	lastScore     *float64
	lastStatus    string
	lastContrib   []contribution
	consecutive   int
	recent        []point
	episodes      []*episode

	cmmsOK     bool
	cmmsError  string
	cmmsLastOK time.Time
	cmmsActive bool
	hostname   string
}

func executableDir() string {
	exe, err := os.Executable()
	if err != nil {
		return "."
	}
	if resolved, err := filepath.EvalSymlinks(exe); err == nil {
		exe = resolved
	}
	return filepath.Dir(exe)
}

func loadConfig(path string) (config, error) {
	var cfg config
	raw, err := os.ReadFile(path)
	if err != nil {
		return cfg, fmt.Errorf("não encontrei %s: baixe o pacote completo no CMMS", path)
	}
	if err := json.Unmarshal(raw, &cfg); err != nil {
		return cfg, fmt.Errorf("config.json inválido: %w", err)
	}
	if cfg.Persistence < 1 {
		cfg.Persistence = 3
	}
	if cfg.MaxGapMinutes < 1 {
		cfg.MaxGapMinutes = 30
	}
	if cfg.UIPort == 0 {
		cfg.UIPort = 8765
	}
	if len(cfg.Params.Variables) == 0 {
		return cfg, errors.New("config.json sem modelo treinado")
	}
	return cfg, nil
}

func (a *app) saveConfig() error {
	raw, _ := json.MarshalIndent(a.cfg, "", "  ")
	return os.WriteFile(a.configPath, raw, 0o600)
}

// ------------------------------------------------------------------ MQTT
func (a *app) brokerLoop() {
	backoff := 2 * time.Second
	for {
		a.mu.Lock()
		url, topic, user, pass := a.cfg.BrokerURL, a.cfg.Topic, a.cfg.BrokerUser, a.cfg.BrokerPass
		a.mu.Unlock()
		if topic == "" {
			a.setBroker(false, "informe o tópico no painel")
			a.waitReconnect(5 * time.Second)
			continue
		}
		log.Printf("conectando em %s, tópico %s", url, topic)
		client, err := connectMQTT(url, user, pass, topic, 30*time.Second)
		if err != nil {
			log.Printf("Mosquitto: %v", err)
			a.setBroker(false, err.Error())
			a.waitReconnect(backoff)
			if backoff < 30*time.Second {
				backoff *= 2
			}
			continue
		}
		backoff = 2 * time.Second
		a.setBroker(true, "")
		log.Printf("conectado ao Mosquitto")
		done := make(chan error, 1)
		go func() { done <- client.run(a.onMessage) }()
		select {
		case err = <-done:
			if err != nil && !errors.Is(err, io.EOF) {
				a.setBroker(false, "conexão perdida: "+err.Error())
			} else {
				a.setBroker(false, "o broker encerrou a conexão")
			}
		case <-a.reconnect:
			a.setBroker(false, "reconectando com a nova configuração")
		}
		client.Close()
		time.Sleep(time.Second)
	}
}

func (a *app) waitReconnect(d time.Duration) {
	select {
	case <-a.reconnect:
	case <-time.After(d):
	}
}

func (a *app) setBroker(connected bool, message string) {
	a.mu.Lock()
	defer a.mu.Unlock()
	if connected && !a.brokerConnected {
		a.brokerSince = time.Now()
	}
	a.brokerConnected = connected
	a.brokerError = message
}

func (a *app) onMessage(topic string, payload []byte) {
	var document any
	if err := json.Unmarshal(payload, &document); err != nil {
		log.Printf("mensagem ignorada em %s: não é JSON", topic)
		return
	}
	now := time.Now()
	readings := expandReadings(document, now)
	a.mu.Lock()
	a.messages++
	a.lastMessageAt = now
	var reached []*episode
	for _, r := range readings {
		if !a.lastReadingAt.IsZero() && !r.At.After(a.lastReadingAt) {
			continue // leitura repetida ou fora de ordem
		}
		result := scoreReading(a.cfg.Params, r.Values)
		if result.Score == nil {
			continue
		}
		if !a.lastReadingAt.IsZero() && r.At.Sub(a.lastReadingAt) > time.Duration(a.cfg.MaxGapMinutes)*time.Minute {
			a.consecutive = 0
		}
		if result.Anomaly {
			a.consecutive++
			a.lastStatus = "anomalia"
		} else {
			a.consecutive = 0
			a.lastStatus = "ok"
		}
		a.readings++
		a.lastReadingAt = r.At
		a.lastScore = result.Score
		a.lastContrib = result.Contributions
		a.recent = append(a.recent, point{At: r.At, Score: *result.Score, Anomaly: result.Anomaly})
		if len(a.recent) > 120 {
			a.recent = a.recent[len(a.recent)-120:]
		}
		if result.Anomaly && a.consecutive == a.cfg.Persistence {
			contrib := result.Contributions
			if len(contrib) > 5 {
				contrib = contrib[:5]
			}
			ep := &episode{At: r.At, Score: *result.Score, Contrib: contrib}
			a.episodes = append([]*episode{ep}, a.episodes...)
			if len(a.episodes) > 20 {
				a.episodes = a.episodes[:20]
			}
			reached = append(reached, ep)
			log.Printf("EPISÓDIO de anomalia em %s (score %.2f): abrindo ordem no CMMS", r.At.Format(time.RFC3339), *result.Score)
		}
	}
	a.mu.Unlock()
	for _, ep := range reached {
		go a.sendEpisode(ep)
	}
}

// ------------------------------------------------------------------ CMMS
func (a *app) post(path string, body any) (int, map[string]any, error) {
	a.mu.Lock()
	base, key := strings.TrimRight(a.cfg.CmmsURL, "/"), a.cfg.APIKey
	a.mu.Unlock()
	raw, _ := json.Marshal(body)
	request, err := http.NewRequest(http.MethodPost, base+path, bytes.NewReader(raw))
	if err != nil {
		return 0, nil, err
	}
	request.Header.Set("Content-Type", "application/json")
	request.Header.Set("X-API-Key", key)
	response, err := (&http.Client{Timeout: 8 * time.Second}).Do(request)
	if err != nil {
		return 0, nil, err
	}
	defer response.Body.Close()
	var decoded map[string]any
	_ = json.NewDecoder(response.Body).Decode(&decoded)
	return response.StatusCode, decoded, nil
}

func detail(body map[string]any, status int) string {
	if text, ok := body["detail"].(string); ok {
		return text
	}
	return fmt.Sprintf("HTTP %d", status)
}

func (a *app) sendEpisode(ep *episode) {
	for attempt := 0; attempt < 360; attempt++ {
		a.mu.Lock()
		payload := map[string]any{
			"model_id": a.cfg.ModelID, "reading_at": ep.At.Format(time.RFC3339Nano),
			"score": ep.Score, "contributions": ep.Contrib, "host": a.hostname,
		}
		a.mu.Unlock()
		status, body, err := a.post("/api/v1/ml/edge/anomaly/", payload)
		a.mu.Lock()
		switch {
		case err != nil:
			ep.Error = "CMMS fora do ar, nova tentativa em 10 s"
		case status == 200 || status == 201:
			ep.Sent, ep.Error = true, ""
			if number, ok := body["order_number"].(float64); ok {
				n := int(number)
				ep.OrderNumber = &n
			}
			ep.NewOrder, _ = body["order_created"].(bool)
			a.mu.Unlock()
			log.Printf("CMMS registrou o episódio (OM %v)", body["order_number"])
			return
		default:
			ep.Error = detail(body, status)
			a.mu.Unlock()
			log.Printf("CMMS recusou o episódio: %s", ep.Error)
			if status >= 400 && status < 500 {
				return
			}
			time.Sleep(10 * time.Second)
			continue
		}
		a.mu.Unlock()
		time.Sleep(10 * time.Second)
	}
}

func (a *app) heartbeatLoop() {
	for {
		a.mu.Lock()
		payload := map[string]any{
			"model_id": a.cfg.ModelID, "broker_connected": a.brokerConnected,
			"broker_url": a.cfg.BrokerURL, "topic": a.cfg.Topic,
			"messages_received": a.messages, "readings_evaluated": a.readings,
			"last_score": a.lastScore, "last_status": a.lastStatus,
			"consecutive": a.consecutive, "host": a.hostname,
		}
		if !a.lastReadingAt.IsZero() {
			payload["last_reading_at"] = a.lastReadingAt.Format(time.RFC3339Nano)
		}
		a.mu.Unlock()
		status, body, err := a.post("/api/v1/ml/edge/heartbeat/", payload)
		a.mu.Lock()
		switch {
		case err != nil:
			a.cmmsOK, a.cmmsError = false, "sem resposta do CMMS em "+a.cfg.CmmsURL
		case status == 200:
			a.cmmsOK, a.cmmsError, a.cmmsLastOK = true, "", time.Now()
			a.cmmsActive, _ = body["active"].(bool)
		case status == 401 || status == 403:
			a.cmmsOK, a.cmmsError = false, "chave recusada: baixe o pacote de novo no CMMS"
		default:
			a.cmmsOK, a.cmmsError = false, detail(body, status)
		}
		a.mu.Unlock()
		time.Sleep(10 * time.Second)
	}
}

// -------------------------------------------------------------------- UI
func (a *app) state() map[string]any {
	a.mu.Lock()
	defer a.mu.Unlock()
	stamp := func(t time.Time) any {
		if t.IsZero() {
			return nil
		}
		return t.Format(time.RFC3339)
	}
	receiving := !a.lastMessageAt.IsZero() && time.Since(a.lastMessageAt) < 2*time.Minute
	return map[string]any{
		"version":  version,
		"model":    map[string]any{"id": a.cfg.ModelID, "name": a.cfg.ModelName, "asset": a.cfg.AssetName, "threshold": a.cfg.Params.Threshold, "persistence": a.cfg.Persistence, "variables": a.cfg.Params.Variables},
		"cmms":     map[string]any{"url": a.cfg.CmmsURL, "ok": a.cmmsOK, "error": a.cmmsError, "last_ok": stamp(a.cmmsLastOK), "active": a.cmmsActive},
		"broker":   map[string]any{"url": a.cfg.BrokerURL, "topic": a.cfg.Topic, "user": a.cfg.BrokerUser, "connected": a.brokerConnected, "error": a.brokerError, "since": stamp(a.brokerSince)},
		"data":     map[string]any{"receiving": receiving, "messages": a.messages, "readings": a.readings, "last_message_at": stamp(a.lastMessageAt), "last_reading_at": stamp(a.lastReadingAt)},
		"detector": map[string]any{"status": a.lastStatus, "score": a.lastScore, "consecutive": a.consecutive, "contributions": a.lastContrib, "recent": a.recent},
		"episodes": a.episodes,
	}
}

func (a *app) serveUI(listener net.Listener) {
	mux := http.NewServeMux()
	mux.HandleFunc("/", func(w http.ResponseWriter, r *http.Request) {
		page, _ := uiFiles.ReadFile("ui.html")
		w.Header().Set("Content-Type", "text/html; charset=utf-8")
		_, _ = w.Write(page)
	})
	mux.HandleFunc("/api/state", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		_ = json.NewEncoder(w).Encode(a.state())
	})
	mux.HandleFunc("/api/config", func(w http.ResponseWriter, r *http.Request) {
		// JSON obrigatório: um site de terceiros não consegue enviar isto sem permissão.
		if r.Method != http.MethodPost || !strings.HasPrefix(r.Header.Get("Content-Type"), "application/json") {
			http.Error(w, "use POST com JSON", http.StatusBadRequest)
			return
		}
		var body struct {
			BrokerURL  string `json:"broker_url"`
			Topic      string `json:"topic"`
			BrokerUser string `json:"broker_user"`
			BrokerPass string `json:"broker_password"`
			CmmsURL    string `json:"cmms_url"`
		}
		if err := json.NewDecoder(r.Body).Decode(&body); err != nil {
			http.Error(w, "JSON inválido", http.StatusBadRequest)
			return
		}
		if _, err := parseBrokerURL(body.BrokerURL); err != nil {
			http.Error(w, err.Error(), http.StatusBadRequest)
			return
		}
		if strings.TrimSpace(body.Topic) == "" {
			http.Error(w, "informe o tópico", http.StatusBadRequest)
			return
		}
		a.mu.Lock()
		a.cfg.BrokerURL = strings.TrimSpace(body.BrokerURL)
		a.cfg.Topic = strings.TrimSpace(body.Topic)
		a.cfg.BrokerUser = strings.TrimSpace(body.BrokerUser)
		if body.BrokerPass != "" || body.BrokerUser == "" {
			a.cfg.BrokerPass = body.BrokerPass
		}
		if strings.TrimSpace(body.CmmsURL) != "" {
			a.cfg.CmmsURL = strings.TrimRight(strings.TrimSpace(body.CmmsURL), "/")
		}
		a.lastReadingAt, a.consecutive = time.Time{}, 0
		err := a.saveConfig()
		a.mu.Unlock()
		select {
		case a.reconnect <- struct{}{}:
		default:
		}
		w.Header().Set("Content-Type", "application/json")
		if err != nil {
			_ = json.NewEncoder(w).Encode(map[string]any{"ok": true, "warning": "aplicado, mas não consegui salvar no arquivo: " + err.Error()})
			return
		}
		_ = json.NewEncoder(w).Encode(map[string]any{"ok": true})
	})
	server := &http.Server{Handler: mux, ReadHeaderTimeout: 5 * time.Second}
	log.Fatal(server.Serve(listener))
}

func openBrowser(url string) {
	var cmd *exec.Cmd
	switch runtime.GOOS {
	case "windows":
		cmd = exec.Command("rundll32", "url.dll,FileProtocolHandler", url)
	case "darwin":
		cmd = exec.Command("open", url)
	default:
		cmd = exec.Command("xdg-open", url)
	}
	_ = cmd.Start()
}

func fail(message string) {
	fmt.Println()
	fmt.Println("ERRO:", message)
	fmt.Println("Pressione Enter para fechar.")
	_, _ = fmt.Scanln()
	os.Exit(1)
}

func main() {
	configPath := flag.String("config", filepath.Join(executableDir(), "config.json"), "arquivo de configuração")
	noBrowser := flag.Bool("no-browser", false, "não abrir o navegador")
	flag.Parse()
	log.SetFlags(log.Ltime)

	cfg, err := loadConfig(*configPath)
	if err != nil {
		fail(err.Error())
	}
	host, _ := os.Hostname()
	a := &app{cfg: cfg, configPath: *configPath, reconnect: make(chan struct{}, 1), hostname: host}

	var listener net.Listener
	port := cfg.UIPort
	for ; port < cfg.UIPort+20; port++ {
		listener, err = net.Listen("tcp", fmt.Sprintf("127.0.0.1:%d", port))
		if err == nil {
			break
		}
	}
	if listener == nil {
		fail("nenhuma porta livre para o painel")
	}
	url := fmt.Sprintf("http://127.0.0.1:%d", port)
	fmt.Println("==============================================================")
	fmt.Println(" CMMS Edge Detector", version)
	fmt.Println(" Modelo:", cfg.ModelName, "· Ativo:", cfg.AssetName)
	fmt.Println(" Painel:", url)
	fmt.Println(" Mantenha esta janela aberta. Feche-a para parar o detector.")
	fmt.Println("==============================================================")

	go a.brokerLoop()
	go a.heartbeatLoop()
	if !*noBrowser {
		go func() { time.Sleep(700 * time.Millisecond); openBrowser(url) }()
	}
	a.serveUI(listener)
}
