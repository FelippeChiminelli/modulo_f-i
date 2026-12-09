//go:build darwin

// Package instalacao copia o agente para a pasta de configuração do usuário, registra um
// LaunchAgent para abrir junto com o macOS e garante uma única instância em execução.
package instalacao

import (
	"errors"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"syscall"
	"time"

	"aucta.com.br/agente/internal/config"
)

const (
	nomeExe           = "AuctaAgente"
	rotulo            = "br.com.aucta.agente"
	nomeTrava         = "agente.lock"
	tentativasLaunchd = 10
	esperaLaunchd     = 500 * time.Millisecond
)

// Mantida aberta enquanto o processo vive: o flock some sozinho quando ele termina.
var trava *os.File

// Instalado diz se este processo é a cópia instalada (e não o Setup baixado).
func Instalado() bool {
	exe, err := os.Executable()
	pasta, errPasta := config.Diretorio()
	if err != nil || errPasta != nil {
		return false
	}
	return filepath.Dir(semAtalhos(exe)) == semAtalhos(pasta)
}

func semAtalhos(caminho string) string {
	if real, err := filepath.EvalSymlinks(caminho); err == nil {
		return real
	}
	return caminho
}

// Instalar substitui a versão em execução, registra o LaunchAgent e abre o agente.
func Instalar() error {
	pasta, err := config.Diretorio()
	if err != nil {
		return err
	}
	destino := filepath.Join(pasta, nomeExe)
	plist, err := caminhoPlist()
	if err != nil {
		return err
	}
	dominio := fmt.Sprintf("gui/%d", os.Getuid())

	_ = exec.Command("launchctl", "bootout", dominio+"/"+rotulo).Run()
	origem, err := os.Executable()
	if err != nil {
		return err
	}
	if err := copiar(origem, destino); err != nil {
		return fmt.Errorf("não foi possível copiar o agente: %w", err)
	}
	if err := os.MkdirAll(filepath.Dir(plist), 0o755); err != nil {
		return err
	}
	if err := os.WriteFile(plist, []byte(conteudoPlist(destino)), 0o644); err != nil {
		return err
	}
	return registrar(dominio, plist)
}

// Desinstalar remove o LaunchAgent e a pasta do agente (programa, log e trava). O launchd não
// reabre o processo atual porque ele sai com sucesso; sem o plist, não abre mais no login.
func Desinstalar() error {
	plist, err := caminhoPlist()
	if err != nil {
		return err
	}
	if err := os.Remove(plist); err != nil && !errors.Is(err, os.ErrNotExist) {
		return err
	}
	pasta, err := config.Diretorio()
	if err != nil {
		return err
	}
	return os.RemoveAll(pasta)
}

// InstanciaUnica devolve false se outra cópia do agente já está rodando.
func InstanciaUnica() bool {
	pasta, err := config.Diretorio()
	if err != nil {
		return true
	}
	arquivo, err := os.OpenFile(filepath.Join(pasta, nomeTrava), os.O_CREATE|os.O_RDWR, 0o600)
	if err != nil {
		return true
	}
	if err := syscall.Flock(int(arquivo.Fd()), syscall.LOCK_EX|syscall.LOCK_NB); err != nil {
		arquivo.Close()
		return false
	}
	trava = arquivo
	return true
}

func caminhoPlist() (string, error) {
	casa, err := os.UserHomeDir()
	if err != nil {
		return "", err
	}
	return filepath.Join(casa, "Library", "LaunchAgents", rotulo+".plist"), nil
}

// KeepAlive só em saída com erro: desconectado no Aucta o agente sai com sucesso e não volta.
func conteudoPlist(executavel string) string {
	return fmt.Sprintf(`<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
	<key>Label</key>
	<string>%s</string>
	<key>ProgramArguments</key>
	<array>
		<string>%s</string>
	</array>
	<key>RunAtLoad</key>
	<true/>
	<key>KeepAlive</key>
	<dict>
		<key>SuccessfulExit</key>
		<false/>
	</dict>
	<key>ProcessType</key>
	<string>Background</string>
</dict>
</plist>
`, rotulo, executavel)
}

// O launchd demora um instante para descarregar a versão anterior depois do bootout.
func registrar(dominio, plist string) error {
	var err error
	for range tentativasLaunchd {
		var saida []byte
		if saida, err = exec.Command("launchctl", "bootstrap", dominio, plist).CombinedOutput(); err == nil {
			return nil
		}
		err = fmt.Errorf("launchctl: %v: %s", err, saida)
		time.Sleep(esperaLaunchd)
	}
	return err
}

// Grava num temporário e renomeia: sobrescrever um executável em uso invalida a assinatura
// que o macOS já carregou e ele mata o processo.
func copiar(origem, destino string) error {
	entrada, err := os.Open(origem)
	if err != nil {
		return err
	}
	defer entrada.Close()
	temporario := destino + ".tmp"
	saida, err := os.OpenFile(temporario, os.O_CREATE|os.O_TRUNC|os.O_WRONLY, 0o755)
	if err != nil {
		return err
	}
	if _, err := io.Copy(saida, entrada); err != nil {
		saida.Close()
		return err
	}
	if err := saida.Close(); err != nil {
		return err
	}
	return os.Rename(temporario, destino)
}
