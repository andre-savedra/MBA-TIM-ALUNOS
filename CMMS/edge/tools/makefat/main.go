// makefat junta binários Mach-O de arquiteturas diferentes num binário universal.
// Uso: go run ./tools/makefat saida entrada-arm64 entrada-amd64
package main

import (
	"debug/macho"
	"encoding/binary"
	"log"
	"os"
)

func main() {
	if len(os.Args) < 4 {
		log.Fatal("uso: makefat saida entrada1 entrada2...")
	}
	const align = 14 // 2^14 = 16 KiB, exigido pelo arm64
	type slice struct {
		cpu, sub uint32
		data     []byte
	}
	var slices []slice
	for _, path := range os.Args[2:] {
		f, err := macho.Open(path)
		if err != nil {
			log.Fatalf("%s: %v", path, err)
		}
		data, err := os.ReadFile(path)
		if err != nil {
			log.Fatal(err)
		}
		slices = append(slices, slice{uint32(f.Cpu), f.SubCpu, data})
		f.Close()
	}
	header := make([]byte, 8+20*len(slices))
	binary.BigEndian.PutUint32(header[0:], 0xCAFEBABE)
	binary.BigEndian.PutUint32(header[4:], uint32(len(slices)))
	offset := uint32(1 << align)
	var body []byte
	for i, s := range slices {
		entry := header[8+20*i:]
		binary.BigEndian.PutUint32(entry[0:], s.cpu)
		binary.BigEndian.PutUint32(entry[4:], s.sub)
		binary.BigEndian.PutUint32(entry[8:], offset)
		binary.BigEndian.PutUint32(entry[12:], uint32(len(s.data)))
		binary.BigEndian.PutUint32(entry[16:], align)
		for uint32(len(header)+len(body)) < offset {
			body = append(body, 0)
		}
		body = append(body, s.data...)
		offset = uint32(len(header)+len(body)+(1<<align)-1) &^ ((1 << align) - 1)
	}
	if err := os.WriteFile(os.Args[1], append(header, body...), 0o755); err != nil {
		log.Fatal(err)
	}
}
