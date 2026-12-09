//go:build !windows && !darwin

// Package aviso mostra mensagens ao vendedor: janela no Windows e no macOS, terminal nos demais.
package aviso

import "fmt"

func Mostrar(mensagem string, _ bool) {
	fmt.Printf("\n%s\n\n", mensagem)
}
