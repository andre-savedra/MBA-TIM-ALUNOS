// Comando fat monta um binário universal Mach-O (fat binary) a partir das
// fatias darwin/arm64 e darwin/amd64 geradas pelo build do app edge.
package main

import (
	"bytes"
	"encoding/binary"
	"errors"
	"flag"
	"fmt"
	"os"
	"path/filepath"
)

const (
	fatMagic      = 0xcafebabe
	fatAlign      = 14   // 2^14, exigido pelo cabeçalho Mach-O fat
	slicePadding  = 4096 // padding físico entre o cabeçalho e cada slice
	cpuTypeARM64  = 0x0100000c
	cpuTypeAMD64  = 0x01000007
	cpuSubtypeARM = 0x00000000 // CPU_SUBTYPE_ARM64_ALL
	cpuSubtypeX86 = 0x00000003 // CPU_SUBTYPE_X86_64_ALL
	fatHeaderSize = 8
	fatArchSize   = 20
)

type fatArch struct {
	cpuType    uint32
	cpuSubtype uint32
	offset     uint32
	size       uint32
	align      uint32
}

type fatSlice struct {
	arch fatArch
	data []byte
}

func alignUp(value, alignment uint32) (uint32, error) {
	if alignment == 0 {
		return value, nil
	}
	remainder := value % alignment
	if remainder == 0 {
		return value, nil
	}
	increment := alignment - remainder
	if value > ^uint32(0)-increment {
		return 0, errors.New("tamanho grande demais para o cabeçalho fat")
	}
	return value + increment, nil
}

func readSlice(path string, cpuType, cpuSubtype uint32) (fatSlice, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return fatSlice{}, fmt.Errorf("ler %s: %w", path, err)
	}
	if len(data) == 0 {
		return fatSlice{}, fmt.Errorf("%s está vazio", path)
	}
	if uint64(len(data)) > uint64(^uint32(0)) {
		return fatSlice{}, fmt.Errorf("%s é grande demais para um binário fat", path)
	}
	return fatSlice{
		arch: fatArch{
			cpuType:    cpuType,
			cpuSubtype: cpuSubtype,
			size:       uint32(len(data)),
			align:      fatAlign,
		},
		data: data,
	}, nil
}

func buildFat(arm64Path, amd64Path, outputPath string) error {
	arm64, err := readSlice(arm64Path, cpuTypeARM64, cpuSubtypeARM)
	if err != nil {
		return err
	}
	amd64, err := readSlice(amd64Path, cpuTypeAMD64, cpuSubtypeX86)
	if err != nil {
		return err
	}
	slices := []*fatSlice{&arm64, &amd64}

	headerSize := uint32(fatHeaderSize + fatArchSize*len(slices))
	offset, err := alignUp(headerSize, slicePadding)
	if err != nil {
		return err
	}
	for _, slice := range slices {
		slice.arch.offset = offset
		next, err := alignUp(offset+slice.arch.size, slicePadding)
		if err != nil {
			return err
		}
		offset = next
	}

	var buffer bytes.Buffer
	if err := binary.Write(&buffer, binary.BigEndian, uint32(fatMagic)); err != nil {
		return err
	}
	if err := binary.Write(&buffer, binary.BigEndian, uint32(len(slices))); err != nil {
		return err
	}
	for _, slice := range slices {
		for _, value := range []uint32{
			slice.arch.cpuType,
			slice.arch.cpuSubtype,
			slice.arch.offset,
			slice.arch.size,
			slice.arch.align,
		} {
			if err := binary.Write(&buffer, binary.BigEndian, value); err != nil {
				return err
			}
		}
	}
	for _, slice := range slices {
		if buffer.Len() > int(slice.arch.offset) {
			return errors.New("sobreposição de slices no binário fat")
		}
		buffer.Write(make([]byte, int(slice.arch.offset)-buffer.Len()))
		buffer.Write(slice.data)
	}

	if directory := filepath.Dir(outputPath); directory != "" && directory != "." {
		if err := os.MkdirAll(directory, 0o755); err != nil {
			return err
		}
	}
	if err := os.WriteFile(outputPath, buffer.Bytes(), 0o755); err != nil {
		return err
	}
	fmt.Printf(
		"fat: %s (%d bytes) - arm64 offset=%d size=%d - amd64 offset=%d size=%d\n",
		outputPath, buffer.Len(),
		arm64.arch.offset, arm64.arch.size,
		amd64.arch.offset, amd64.arch.size,
	)
	return nil
}

func main() {
	arm64Path := flag.String("arm64", "", "fatia darwin/arm64")
	amd64Path := flag.String("amd64", "", "fatia darwin/amd64")
	outputPath := flag.String("out", "", "arquivo universal de saída")
	flag.Parse()

	arguments := flag.Args()
	if *arm64Path == "" && len(arguments) > 0 {
		*arm64Path = arguments[0]
	}
	if *amd64Path == "" && len(arguments) > 1 {
		*amd64Path = arguments[1]
	}
	if *outputPath == "" && len(arguments) > 2 {
		*outputPath = arguments[2]
	}
	if *arm64Path == "" || *amd64Path == "" || *outputPath == "" {
		fmt.Fprintln(os.Stderr, "uso: fat -arm64 <fatia-arm64> -amd64 <fatia-amd64> -out <universal>")
		flag.PrintDefaults()
		os.Exit(2)
	}
	if err := buildFat(*arm64Path, *amd64Path, *outputPath); err != nil {
		fmt.Fprintf(os.Stderr, "fat: %v\n", err)
		os.Exit(1)
	}
}
