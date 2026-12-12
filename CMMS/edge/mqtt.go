package main

// Cliente MQTT 3.1.1 mínimo: conecta, assina com QoS 1, recebe e confirma.
// Aceita mqtt://, mqtts://, ws:// e wss://.

import (
	"bufio"
	"crypto/rand"
	"crypto/tls"
	"encoding/hex"
	"errors"
	"fmt"
	"io"
	"net"
	"net/url"
	"strconv"
	"strings"
	"sync"
	"time"
)

type mqttTransport interface {
	io.ReadWriteCloser
	SetReadDeadline(time.Time) error
}

type tcpTransport struct{ net.Conn }

type mqttClient struct {
	transport mqttTransport
	reader    *bufio.Reader
	wmu       sync.Mutex
	keepalive time.Duration
}

type brokerAddress struct {
	scheme, host, path string
	port               int
	websocket, tls     bool
}

func parseBrokerURL(raw string) (brokerAddress, error) {
	raw = strings.TrimSpace(raw)
	if raw == "" {
		return brokerAddress{}, errors.New("informe o endereço do Mosquitto")
	}
	if !strings.Contains(raw, "://") {
		raw = "mqtt://" + raw
	}
	parsed, err := url.Parse(raw)
	if err != nil || parsed.Hostname() == "" {
		return brokerAddress{}, fmt.Errorf("endereço inválido: %s", raw)
	}
	address := brokerAddress{scheme: strings.ToLower(parsed.Scheme), host: parsed.Hostname(), path: parsed.Path}
	defaults := map[string]int{"mqtt": 1883, "tcp": 1883, "mqtts": 8883, "ssl": 8883, "ws": 80, "wss": 443}
	port, ok := defaults[address.scheme]
	if !ok {
		return brokerAddress{}, fmt.Errorf("use mqtt://, mqtts://, ws:// ou wss:// (recebi %s://)", address.scheme)
	}
	if parsed.Port() != "" {
		port, _ = strconv.Atoi(parsed.Port())
	}
	address.port = port
	address.websocket = address.scheme == "ws" || address.scheme == "wss"
	address.tls = address.scheme == "mqtts" || address.scheme == "ssl" || address.scheme == "wss"
	if address.websocket && address.path == "" {
		address.path = "/mqtt"
	}
	return address, nil
}

func encodeLength(n int) []byte {
	var out []byte
	for {
		digit := byte(n % 128)
		n /= 128
		if n > 0 {
			digit |= 0x80
		}
		out = append(out, digit)
		if n == 0 {
			return out
		}
	}
}

func mqttString(s string) []byte {
	return append([]byte{byte(len(s) >> 8), byte(len(s))}, []byte(s)...)
}

func connectMQTT(raw, username, password, topic string, keepalive time.Duration) (*mqttClient, error) {
	address, err := parseBrokerURL(raw)
	if err != nil {
		return nil, err
	}
	timeout := 8 * time.Second
	var transport mqttTransport
	if address.websocket {
		ws, err := dialWebSocket(address.host, address.port, address.path, address.tls, timeout)
		if err != nil {
			return nil, err
		}
		transport = ws
	} else {
		target := net.JoinHostPort(address.host, strconv.Itoa(address.port))
		dialer := &net.Dialer{Timeout: timeout}
		var conn net.Conn
		if address.tls {
			conn, err = tls.DialWithDialer(dialer, "tcp", target, &tls.Config{ServerName: address.host})
		} else {
			conn, err = dialer.Dial("tcp", target)
		}
		if err != nil {
			return nil, err
		}
		transport = tcpTransport{conn}
	}
	client := &mqttClient{transport: transport, reader: bufio.NewReader(transport), keepalive: keepalive}

	idBytes := make([]byte, 4)
	_, _ = rand.Read(idBytes)
	flags := byte(0x02) // sessão limpa
	payload := mqttString("cmms-edge-" + hex.EncodeToString(idBytes))
	if username != "" {
		flags |= 0x80
		payload = append(payload, mqttString(username)...)
		if password != "" {
			flags |= 0x40
			payload = append(payload, mqttString(password)...)
		}
	}
	seconds := int(keepalive.Seconds())
	variable := append(mqttString("MQTT"), 4, flags, byte(seconds>>8), byte(seconds))
	if err := client.send(0x10, append(variable, payload...)); err != nil {
		client.Close()
		return nil, err
	}
	_ = transport.SetReadDeadline(time.Now().Add(timeout))
	kind, body, err := client.readPacket()
	if err != nil {
		client.Close()
		return nil, fmt.Errorf("sem resposta do broker: %w", err)
	}
	if kind != 0x20 || len(body) < 2 {
		client.Close()
		return nil, errors.New("resposta inesperada do broker")
	}
	if body[1] != 0 {
		client.Close()
		reasons := map[byte]string{1: "versão de protocolo recusada", 2: "client id recusado", 3: "broker indisponível", 4: "usuário ou senha incorretos", 5: "não autorizado"}
		return nil, fmt.Errorf("broker recusou a conexão: %s", reasons[body[1]])
	}
	// SUBSCRIBE com QoS 1.
	if err := client.send(0x82, append(append([]byte{0, 1}, mqttString(topic)...), 1)); err != nil {
		client.Close()
		return nil, err
	}
	return client, nil
}

func (c *mqttClient) send(header byte, body []byte) error {
	c.wmu.Lock()
	defer c.wmu.Unlock()
	packet := append([]byte{header}, encodeLength(len(body))...)
	_, err := c.transport.Write(append(packet, body...))
	return err
}

func (c *mqttClient) readPacket() (byte, []byte, error) {
	header, err := c.reader.ReadByte()
	if err != nil {
		return 0, nil, err
	}
	length, multiplier := 0, 1
	for i := 0; i < 4; i++ {
		digit, err := c.reader.ReadByte()
		if err != nil {
			return 0, nil, err
		}
		length += int(digit&0x7F) * multiplier
		if digit&0x80 == 0 {
			break
		}
		multiplier *= 128
	}
	body := make([]byte, length)
	if _, err := io.ReadFull(c.reader, body); err != nil {
		return 0, nil, err
	}
	return header, body, nil
}

// Loop bloqueante: entrega cada PUBLISH recebido; termina em erro ou desconexão.
func (c *mqttClient) run(onMessage func(topic string, payload []byte)) error {
	stop := make(chan struct{})
	defer close(stop)
	go func() {
		ticker := time.NewTicker(c.keepalive / 2)
		defer ticker.Stop()
		for {
			select {
			case <-stop:
				return
			case <-ticker.C:
				_ = c.send(0xC0, nil)
			}
		}
	}()
	for {
		_ = c.transport.SetReadDeadline(time.Now().Add(c.keepalive * 3 / 2))
		header, body, err := c.readPacket()
		if err != nil {
			return err
		}
		switch header >> 4 {
		case 3: // PUBLISH
			qos := (header >> 1) & 0x03
			if len(body) < 2 {
				continue
			}
			size := int(body[0])<<8 | int(body[1])
			if len(body) < 2+size {
				continue
			}
			topic := string(body[2 : 2+size])
			rest := body[2+size:]
			if qos > 0 && len(rest) >= 2 {
				id := rest[:2]
				rest = rest[2:]
				if qos == 1 {
					_ = c.send(0x40, id)
				} else {
					_ = c.send(0x50, id)
				}
			}
			onMessage(topic, rest)
		case 6: // PUBREL (QoS 2)
			if len(body) >= 2 {
				_ = c.send(0x70, body[:2])
			}
		case 9: // SUBACK
			if len(body) >= 3 && body[2] == 0x80 {
				return errors.New("o broker recusou a assinatura do tópico (verifique a ACL)")
			}
		}
	}
}

func (c *mqttClient) Close() error {
	_ = c.send(0xE0, nil)
	return c.transport.Close()
}
