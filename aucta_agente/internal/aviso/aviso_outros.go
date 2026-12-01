//go:build !windows

// Package aviso mostra mensagens ao vendedor: janela no Windows, terminal nos demais.
package aviso

import "fmt"

func Mostrar(mensagem string, _ bool) {
	fmt.Printf("\n%s\n\n", mensagem)
}
