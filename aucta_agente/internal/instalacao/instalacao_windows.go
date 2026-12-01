//go:build windows

// Package instalacao copia o agente para a pasta do usuário, registra a abertura junto com o
// Windows e garante uma única instância em execução.
package instalacao

import (
	"errors"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"syscall"
	"time"

	"golang.org/x/sys/windows"
	"golang.org/x/sys/windows/registry"
)

const (
	nomeExe         = "AuctaAgente.exe"
	chaveIniciar    = `Software\Microsoft\Windows\CurrentVersion\Run`
	valorIniciar    = "AuctaAgente"
	nomeMutex       = `Local\AuctaAgente`
	semJanela       = 0x08000000 // CREATE_NO_WINDOW
	tentativasCopia = 10
)

// Instalado diz se este processo é a cópia instalada (e não o Setup baixado).
func Instalado() bool {
	exe, err := os.Executable()
	pasta, errPasta := pasta()
	return err == nil && errPasta == nil && strings.EqualFold(filepath.Dir(exe), pasta)
}

// Instalar substitui a versão em execução, registra o início automático e abre o agente.
func Instalar() error {
	destinoPasta, err := pasta()
	if err != nil {
		return err
	}
	if err := os.MkdirAll(destinoPasta, 0o755); err != nil {
		return err
	}
	destino := filepath.Join(destinoPasta, nomeExe)

	_ = comando("taskkill", "/F", "/IM", nomeExe).Run()
	origem, err := os.Executable()
	if err != nil {
		return err
	}
	if err := copiarComEspera(origem, destino); err != nil {
		return fmt.Errorf("não foi possível copiar o agente: %w", err)
	}

	chave, _, err := registry.CreateKey(registry.CURRENT_USER, chaveIniciar, registry.SET_VALUE)
	if err != nil {
		return err
	}
	defer chave.Close()
	if err := chave.SetStringValue(valorIniciar, `"`+destino+`"`); err != nil {
		return err
	}

	processo := comando(destino)
	if err := processo.Start(); err != nil {
		return err
	}
	return processo.Process.Release()
}

// InstanciaUnica devolve false se outra cópia do agente já está rodando.
func InstanciaUnica() bool {
	nome, err := windows.UTF16PtrFromString(nomeMutex)
	if err != nil {
		return true
	}
	_, err = windows.CreateMutex(nil, false, nome)
	return !errors.Is(err, windows.ERROR_ALREADY_EXISTS)
}

func pasta() (string, error) {
	base := os.Getenv("LOCALAPPDATA")
	if base == "" {
		return "", errors.New("LOCALAPPDATA não definido")
	}
	return filepath.Join(base, "Programs", "AuctaAgente"), nil
}

func comando(nome string, args ...string) *exec.Cmd {
	cmd := exec.Command(nome, args...)
	cmd.SysProcAttr = &syscall.SysProcAttr{HideWindow: true, CreationFlags: semJanela}
	return cmd
}

// O Windows demora um instante para liberar o arquivo depois de encerrar o processo antigo.
func copiarComEspera(origem, destino string) error {
	var err error
	for range tentativasCopia {
		if err = copiar(origem, destino); err == nil {
			return nil
		}
		time.Sleep(500 * time.Millisecond)
	}
	return err
}

func copiar(origem, destino string) error {
	entrada, err := os.Open(origem)
	if err != nil {
		return err
	}
	defer entrada.Close()
	saida, err := os.Create(destino)
	if err != nil {
		return err
	}
	if _, err := io.Copy(saida, entrada); err != nil {
		saida.Close()
		return err
	}
	return saida.Close()
}
