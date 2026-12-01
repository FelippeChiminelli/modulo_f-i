//go:build !windows

// Package instalacao: fora do Windows o agente roda direto da pasta extraída, sem instalar.
package instalacao

func Instalado() bool { return true }

func Instalar() error { return nil }

func InstanciaUnica() bool { return true }
