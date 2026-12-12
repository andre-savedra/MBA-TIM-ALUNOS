package main

// Cliente MQTT 3.1.1 mínimo (sem bibliotecas externas) com transporte TCP/TLS
// e WebSocket. Suporta mqtt://, mqtts://, ws:// e wss://.

import (
	"bufio"
	"context"
	"crypto/rand"
	"crypto/sha1"
	"crypto/tls"
	"encoding/base64"
	"encoding/binary"
	"encoding/hex"
	"errors"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/url"
	"strconv"
	"strings"
	"sync"
	"time"
)

const (
	mqttDefaultPort  = 1883
	mqttsDefaultPort = 8883
	wsDefaultPort    = 80
	wssDefaultPort   = 443

	mqttKeepAlive   = 60 * time.Second
	mqttPingPeriod  = 30 * time.Second
	mqttDialTimeout = 10 * time.Second
	maxMQTTPacket   = 16 * 1024 * 1024
	maxWSFrame      = 16 * 1024 * 1024
	wsGUID          = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
)

// brokerURL é o resultado do parse de um endereço de broker.
type brokerURL struct {
	Scheme   string
	Host     string
	Port     int
	Path     string
	RawQuery string
	TLS      bool
}

// parseBrokerURL valida e completa porta/path padrão de mqtt, mqtts, ws e wss.
func parseBrokerURL(raw string) (*brokerURL, error) {
	raw = strings.TrimSpace(raw)
	if raw == "" {
		return nil, errors.New("broker_url vazio")
	}
	// Configuração local costuma vir só como host:porta (TCP, sem WebSocket).
	if !strings.Contains(raw, "://") {
		raw = "mqtt://" + raw
	}
	parsed, err := url.Parse(raw)
	if err != nil {
		return nil, fmt.Errorf("broker_url inválida: %w", err)
	}
	scheme := strings.ToLower(parsed.Scheme)
	defaults := map[string]int{
		"mqtt":  mqttDefaultPort,
		"mqtts": mqttsDefaultPort,
		"ws":    wsDefaultPort,
		"wss":   wssDefaultPort,
	}
	defaultPort, ok := defaults[scheme]
	if !ok {
		return nil, fmt.Errorf(
			"esquema %q não suportado (use mqtt, mqtts, ws ou wss)", parsed.Scheme,
		)
	}
	host := parsed.Hostname()
	if host == "" {
		return nil, errors.New("broker_url sem host")
	}
	port := defaultPort
	if text := parsed.Port(); text != "" {
		value, err := strconv.Atoi(text)
		if err != nil || value < 1 || value > 65535 {
			return nil, fmt.Errorf("porta inválida em broker_url: %q", text)
		}
		port = value
	}
	path := parsed.Path
	if path == "" && (scheme == "ws" || scheme == "wss") {
		path = "/mqtt"
	}
	return &brokerURL{
		Scheme:   scheme,
		Host:     host,
		Port:     port,
		Path:     path,
		RawQuery: parsed.RawQuery,
		TLS:      scheme == "mqtts" || scheme == "wss",
	}, nil
}

func randomClientID() string {
	buffer := make([]byte, 8)
	if _, err := rand.Read(buffer); err != nil {
		return fmt.Sprintf("cmms-edge-%d", time.Now().UnixNano())
	}
	return "cmms-edge-" + hex.EncodeToString(buffer)
}

// ---------------------------------------------------------------------------
// Transporte WebSocket
// ---------------------------------------------------------------------------

type wsConn struct {
	conn    net.Conn
	reader  *bufio.Reader
	writeMu sync.Mutex
	buffer  []byte
}

func websocketAccept(key string) string {
	sum := sha1.Sum([]byte(key + wsGUID))
	return base64.StdEncoding.EncodeToString(sum[:])
}

func hostHeader(bu *brokerURL) string {
	if strings.Contains(bu.Host, ":") { // IPv6 literal precisa de colchetes
		return net.JoinHostPort(bu.Host, strconv.Itoa(bu.Port))
	}
	defaultPort := false
	switch bu.Scheme {
	case "ws":
		defaultPort = bu.Port == wsDefaultPort
	case "wss":
		defaultPort = bu.Port == wssDefaultPort
	case "mqtt":
		defaultPort = bu.Port == mqttDefaultPort
	case "mqtts":
		defaultPort = bu.Port == mqttsDefaultPort
	}
	if defaultPort {
		return bu.Host
	}
	return net.JoinHostPort(bu.Host, strconv.Itoa(bu.Port))
}

func dialWebSocket(ctx context.Context, bu *brokerURL) (net.Conn, error) {
	address := net.JoinHostPort(bu.Host, strconv.Itoa(bu.Port))
	dialer := &net.Dialer{Timeout: mqttDialTimeout}
	raw, err := dialer.DialContext(ctx, "tcp", address)
	if err != nil {
		return nil, err
	}
	conn := raw
	if bu.TLS {
		tlsConn := tls.Client(raw, &tls.Config{
			ServerName: bu.Host,
			MinVersion: tls.VersionTLS12,
		})
		if err := tlsConn.HandshakeContext(ctx); err != nil {
			raw.Close()
			return nil, err
		}
		conn = tlsConn
	}

	keyBytes := make([]byte, 16)
	if _, err := rand.Read(keyBytes); err != nil {
		conn.Close()
		return nil, err
	}
	key := base64.StdEncoding.EncodeToString(keyBytes)
	path := bu.Path
	if path == "" {
		path = "/mqtt"
	}
	if bu.RawQuery != "" {
		path += "?" + bu.RawQuery
	}
	request := fmt.Sprintf(
		"GET %s HTTP/1.1\r\n"+
			"Host: %s\r\n"+
			"Upgrade: websocket\r\n"+
			"Connection: Upgrade\r\n"+
			"Sec-WebSocket-Key: %s\r\n"+
			"Sec-WebSocket-Version: 13\r\n"+
			"Sec-WebSocket-Protocol: mqtt\r\n\r\n",
		path, hostHeader(bu), key,
	)
	conn.SetDeadline(time.Now().Add(mqttDialTimeout))
	if _, err := io.WriteString(conn, request); err != nil {
		conn.Close()
		return nil, err
	}
	reader := bufio.NewReader(conn)
	response, err := http.ReadResponse(reader, &http.Request{Method: http.MethodGet})
	if err != nil {
		conn.Close()
		return nil, fmt.Errorf("handshake websocket: %w", err)
	}
	if response.StatusCode != http.StatusSwitchingProtocols {
		conn.Close()
		return nil, fmt.Errorf("handshake websocket: HTTP %d", response.StatusCode)
	}
	if !strings.EqualFold(response.Header.Get("Upgrade"), "websocket") {
		conn.Close()
		return nil, errors.New("handshake websocket: Upgrade ausente")
	}
	if accept := response.Header.Get("Sec-WebSocket-Accept"); accept != websocketAccept(key) {
		conn.Close()
		return nil, errors.New("handshake websocket: Sec-WebSocket-Accept inválido")
	}
	conn.SetDeadline(time.Time{})
	return &wsConn{conn: conn, reader: reader}, nil
}

func (w *wsConn) LocalAddr() net.Addr  { return w.conn.LocalAddr() }
func (w *wsConn) RemoteAddr() net.Addr { return w.conn.RemoteAddr() }

func (w *wsConn) SetDeadline(moment time.Time) error { return w.conn.SetDeadline(moment) }

func (w *wsConn) SetReadDeadline(moment time.Time) error { return w.conn.SetReadDeadline(moment) }

func (w *wsConn) SetWriteDeadline(moment time.Time) error { return w.conn.SetWriteDeadline(moment) }

func (w *wsConn) Close() error {
	w.writeMu.Lock()
	_ = w.writeFrameLocked(0x8, nil)
	w.writeMu.Unlock()
	return w.conn.Close()
}

func (w *wsConn) nextFrame() (byte, []byte, error) {
	header := make([]byte, 2)
	if _, err := io.ReadFull(w.reader, header); err != nil {
		return 0, nil, err
	}
	opcode := header[0] & 0x0f
	masked := header[1]&0x80 != 0
	length := int64(header[1] & 0x7f)
	switch length {
	case 126:
		extended := make([]byte, 2)
		if _, err := io.ReadFull(w.reader, extended); err != nil {
			return 0, nil, err
		}
		length = int64(binary.BigEndian.Uint16(extended))
	case 127:
		extended := make([]byte, 8)
		if _, err := io.ReadFull(w.reader, extended); err != nil {
			return 0, nil, err
		}
		value := binary.BigEndian.Uint64(extended)
		if value > maxWSFrame {
			return 0, nil, errors.New("frame websocket grande demais")
		}
		length = int64(value)
	}
	if length < 0 || length > maxWSFrame {
		return 0, nil, errors.New("frame websocket grande demais")
	}
	var mask []byte
	if masked {
		mask = make([]byte, 4)
		if _, err := io.ReadFull(w.reader, mask); err != nil {
			return 0, nil, err
		}
	}
	payload := make([]byte, length)
	if _, err := io.ReadFull(w.reader, payload); err != nil {
		return 0, nil, err
	}
	if masked {
		for index := range payload {
			payload[index] ^= mask[index%4]
		}
	}
	return opcode, payload, nil
}

func (w *wsConn) Read(buffer []byte) (int, error) {
	for len(w.buffer) == 0 {
		opcode, payload, err := w.nextFrame()
		if err != nil {
			return 0, err
		}
		switch opcode {
		case 0x8: // close: responde e encerra
			w.writeMu.Lock()
			_ = w.writeFrameLocked(0x8, payload)
			w.writeMu.Unlock()
			return 0, io.EOF
		case 0x9: // ping: responde com pong
			w.writeMu.Lock()
			_ = w.writeFrameLocked(0xA, payload)
			w.writeMu.Unlock()
			continue
		case 0xA: // pong
			continue
		case 0x0, 0x1, 0x2: // continuação, texto ou binário
			w.buffer = payload
		default:
			continue
		}
	}
	read := copy(buffer, w.buffer)
	w.buffer = w.buffer[read:]
	return read, nil
}

func (w *wsConn) Write(payload []byte) (int, error) {
	w.writeMu.Lock()
	defer w.writeMu.Unlock()
	if err := w.writeFrameLocked(0x2, payload); err != nil {
		return 0, err
	}
	return len(payload), nil
}

// writeFrameLocked envia um frame final mascarado (todo cliente deve mascarar).
func (w *wsConn) writeFrameLocked(opcode byte, payload []byte) error {
	header := make([]byte, 0, 14)
	header = append(header, 0x80|opcode)
	length := len(payload)
	switch {
	case length < 126:
		header = append(header, byte(length)|0x80)
	case length <= 65535:
		header = append(header, 126|0x80, byte(length>>8), byte(length))
	default:
		header = append(header, 127|0x80)
		var encoded [8]byte
		binary.BigEndian.PutUint64(encoded[:], uint64(length))
		header = append(header, encoded[:]...)
	}
	mask := make([]byte, 4)
	if _, err := rand.Read(mask); err != nil {
		return err
	}
	header = append(header, mask...)
	masked := make([]byte, length)
	for index, value := range payload {
		masked[index] = value ^ mask[index%4]
	}
	frame := append(header, masked...)
	w.conn.SetWriteDeadline(time.Now().Add(mqttDialTimeout))
	_, err := w.conn.Write(frame)
	return err
}

// ---------------------------------------------------------------------------
// MQTT 3.1.1
// ---------------------------------------------------------------------------

type mqttConfig struct {
	BrokerURL string
	Topic     string
	Username  string
	Password  string
	ClientID  string

	OnMessage func(topic string, payload []byte)
	OnState   func(connected bool, err error)
}

type mqttClient struct {
	config mqttConfig
}

func newMQTTClient(config mqttConfig) *mqttClient {
	if config.ClientID == "" {
		config.ClientID = randomClientID()
	}
	return &mqttClient{config: config}
}

func (c *mqttClient) state(connected bool, err error) {
	if c.config.OnState != nil {
		c.config.OnState(connected, err)
	}
}

// Run mantém a conexão com backoff exponencial 1, 2, 4 ... 60 s.
func (c *mqttClient) Run(ctx context.Context) {
	backoff := time.Second
	for {
		if ctx.Err() != nil {
			c.state(false, ctx.Err())
			return
		}
		connected, err := c.session(ctx)
		if ctx.Err() != nil {
			c.state(false, nil)
			return
		}
		c.state(false, err)
		if connected {
			backoff = time.Second
		}
		if !sleepContext(ctx, backoff) {
			return
		}
		backoff *= 2
		if backoff > 60*time.Second {
			backoff = 60 * time.Second
		}
	}
}

func sleepContext(ctx context.Context, duration time.Duration) bool {
	timer := time.NewTimer(duration)
	defer timer.Stop()
	select {
	case <-ctx.Done():
		return false
	case <-timer.C:
		return true
	}
}

type mqttSession struct {
	conn   net.Conn
	writeM sync.Mutex
}

func (s *mqttSession) write(packet []byte) error {
	s.writeM.Lock()
	defer s.writeM.Unlock()
	s.conn.SetWriteDeadline(time.Now().Add(mqttDialTimeout))
	_, err := s.conn.Write(packet)
	return err
}

func (c *mqttClient) session(ctx context.Context) (bool, error) {
	broker, err := parseBrokerURL(c.config.BrokerURL)
	if err != nil {
		return false, err
	}
	var conn net.Conn
	if broker.Scheme == "ws" || broker.Scheme == "wss" {
		conn, err = dialWebSocket(ctx, broker)
	} else {
		conn, err = dialMQTTBroker(ctx, broker)
	}
	if err != nil {
		return false, err
	}
	defer conn.Close()

	finished := make(chan struct{})
	defer close(finished)
	go func() {
		select {
		case <-ctx.Done():
			conn.Close()
		case <-finished:
		}
	}()

	writer := &mqttSession{conn: conn}
	connect := encodeConnect(c.config.ClientID, c.config.Username, c.config.Password, mqttKeepAlive)
	if err := writer.write(connect); err != nil {
		return false, err
	}
	conn.SetReadDeadline(time.Now().Add(mqttDialTimeout))
	header, body, err := readPacket(conn)
	conn.SetReadDeadline(time.Time{})
	if err != nil {
		return false, err
	}
	if header>>4 != 2 {
		return false, fmt.Errorf("MQTT: esperava CONNACK, recebeu tipo %d", header>>4)
	}
	if len(body) < 2 {
		return false, errors.New("MQTT: CONNACK truncado")
	}
	if code := body[1]; code != 0 {
		return false, fmt.Errorf("MQTT: conexão recusada (código %d)", code)
	}

	subscribe := encodeSubscribe(1, c.config.Topic, 1)
	if err := writer.write(subscribe); err != nil {
		return false, err
	}
	c.state(true, nil)

	pingCtx, stopPing := context.WithCancel(ctx)
	defer stopPing()
	go func() {
		ticker := time.NewTicker(mqttPingPeriod)
		defer ticker.Stop()
		for {
			select {
			case <-pingCtx.Done():
				return
			case <-ticker.C:
				if err := writer.write([]byte{0xC0, 0x00}); err != nil {
					conn.Close()
					return
				}
			}
		}
	}()

	for {
		header, body, err := readPacket(conn)
		if err != nil {
			if ctx.Err() != nil {
				return true, nil
			}
			return true, err
		}
		switch header >> 4 {
		case 3: // PUBLISH
			topic, payload, qos, packetID, err := parsePublish(header, body)
			if err != nil {
				return true, err
			}
			if c.config.OnMessage != nil {
				c.config.OnMessage(topic, payload)
			}
			if qos == 1 {
				if err := writer.write(encodePubAck(packetID)); err != nil {
					return true, err
				}
			}
		case 13: // PINGRESP
		case 14: // DISCONNECT
			return true, errors.New("MQTT: broker encerrou a conexão")
		}
	}
}

func dialMQTTBroker(ctx context.Context, broker *brokerURL) (net.Conn, error) {
	address := net.JoinHostPort(broker.Host, strconv.Itoa(broker.Port))
	dialer := &net.Dialer{Timeout: mqttDialTimeout}
	conn, err := dialer.DialContext(ctx, "tcp", address)
	if err != nil {
		return nil, err
	}
	if broker.TLS {
		tlsConn := tls.Client(conn, &tls.Config{
			ServerName: broker.Host,
			MinVersion: tls.VersionTLS12,
		})
		if err := tlsConn.HandshakeContext(ctx); err != nil {
			conn.Close()
			return nil, err
		}
		return tlsConn, nil
	}
	return conn, nil
}

func readPacket(reader io.Reader) (byte, []byte, error) {
	header := make([]byte, 1)
	if _, err := io.ReadFull(reader, header); err != nil {
		return 0, nil, err
	}
	length, err := readRemainingLength(reader)
	if err != nil {
		return 0, nil, err
	}
	if length < 0 || length > maxMQTTPacket {
		return 0, nil, errors.New("MQTT: pacote grande demais")
	}
	body := make([]byte, length)
	if _, err := io.ReadFull(reader, body); err != nil {
		return 0, nil, err
	}
	return header[0], body, nil
}

func readRemainingLength(reader io.Reader) (int, error) {
	multiplier := 1
	value := 0
	for index := 0; index < 4; index++ {
		byteBuffer := make([]byte, 1)
		if _, err := io.ReadFull(reader, byteBuffer); err != nil {
			return 0, err
		}
		digit := int(byteBuffer[0])
		value += (digit & 0x7f) * multiplier
		if digit&0x80 == 0 {
			return value, nil
		}
		multiplier *= 128
	}
	return 0, errors.New("MQTT: remaining length inválido")
}

func encodeRemainingLength(length int) []byte {
	encoded := make([]byte, 0, 4)
	for {
		digit := byte(length % 128)
		length /= 128
		if length > 0 {
			digit |= 0x80
		}
		encoded = append(encoded, digit)
		if length == 0 {
			return encoded
		}
	}
}

func appendUTF8(buffer []byte, text string) []byte {
	buffer = append(buffer, byte(len(text)>>8), byte(len(text)))
	return append(buffer, []byte(text)...)
}

func encodeConnect(clientID, username, password string, keepAlive time.Duration) []byte {
	flags := byte(0x02) // clean session
	useUser := username != ""
	usePassword := password != "" && useUser
	if useUser {
		flags |= 0x80
	}
	if usePassword {
		flags |= 0x40
	}
	keepAliveSeconds := uint16(keepAlive / time.Second)

	body := make([]byte, 0, 32)
	body = append(body, 0x00, 0x04, 'M', 'Q', 'T', 'T', 0x04, flags)
	body = append(body, byte(keepAliveSeconds>>8), byte(keepAliveSeconds))
	body = appendUTF8(body, clientID)
	if useUser {
		body = appendUTF8(body, username)
	}
	if usePassword {
		body = appendUTF8(body, password)
	}

	packet := []byte{0x10}
	packet = append(packet, encodeRemainingLength(len(body))...)
	return append(packet, body...)
}

func encodeSubscribe(packetID uint16, topic string, qos byte) []byte {
	body := []byte{byte(packetID >> 8), byte(packetID)}
	body = appendUTF8(body, topic)
	body = append(body, qos)
	packet := []byte{0x82}
	packet = append(packet, encodeRemainingLength(len(body))...)
	return append(packet, body...)
}

func encodePubAck(packetID uint16) []byte {
	return []byte{0x40, 0x02, byte(packetID >> 8), byte(packetID)}
}

func parsePublish(header byte, body []byte) (string, []byte, int, uint16, error) {
	if len(body) < 2 {
		return "", nil, 0, 0, errors.New("MQTT: PUBLISH truncado")
	}
	qos := int((header >> 1) & 0x03)
	topicLength := int(binary.BigEndian.Uint16(body[:2]))
	offset := 2
	if topicLength < 0 || offset+topicLength > len(body) {
		return "", nil, 0, 0, errors.New("MQTT: tópico inválido")
	}
	topic := string(body[offset : offset+topicLength])
	offset += topicLength
	var packetID uint16
	if qos > 0 {
		if offset+2 > len(body) {
			return "", nil, 0, 0, errors.New("MQTT: packet id ausente")
		}
		packetID = binary.BigEndian.Uint16(body[offset : offset+2])
		offset += 2
	}
	return topic, body[offset:], qos, packetID, nil
}
