//go:build windows

// Package aviso mostra mensagens ao vendedor: janela no Windows e no macOS, terminal nos demais.
package aviso

import "golang.org/x/sys/windows"

const (
	iconeInformacao = 0x40
	iconeErro       = 0x10
)

func Mostrar(mensagem string, erro bool) {
	icone := uint32(iconeInformacao)
	if erro {
		icone = iconeErro
	}
	texto, errTexto := windows.UTF16PtrFromString(mensagem)
	titulo, errTitulo := windows.UTF16PtrFromString("Aucta Agente")
	if errTexto != nil || errTitulo != nil {
		return
	}
	_, _ = windows.MessageBox(0, texto, titulo, icone)
}
