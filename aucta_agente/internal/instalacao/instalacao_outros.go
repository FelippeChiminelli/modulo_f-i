//go:build !windows && !darwin

// Package instalacao: fora do Windows e do macOS o agente roda direto da pasta extraída, sem instalar.
package instalacao

func Instalado() bool { return true }

func Instalar() error { return nil }

func InstanciaUnica() bool { return true }

func Desinstalar() error { return nil }
