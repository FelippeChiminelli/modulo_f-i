package main

import (
	"context"
	"errors"
	"fmt"
	"log"
	"os"
	"os/signal"
	"path/filepath"
	"runtime"
	"syscall"

	"aucta.com.br/agente/internal/api"
	"aucta.com.br/agente/internal/ativacao"
	"aucta.com.br/agente/internal/aviso"
	"aucta.com.br/agente/internal/config"
	"aucta.com.br/agente/internal/instalacao"
)

// Definidos no build com -ldflags "-X main.apiURL=... -X main.versao=...".
var (
	apiURL = "https://api-crm-modulo-fi.0smdly.easypanel.host"
	versao = "dev"
)

const (
	nomeLog       = "agente.log"
	tamanhoMaxLog = 1 << 20
)

func main() {
	if url := os.Getenv("AUCTA_FI_API_URL"); url != "" {
		apiURL = url
	}
	sistema, err := sistemaSuportado()
	if err != nil {
		log.Fatal(err)
	}
	configurarLog()
	log.Printf("Aucta Agente %s", versao)

	ctx, cancelar := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer cancelar()

	if !instalacao.Instalado() {
		instalar(ctx, sistema)
		return
	}
	if !instalacao.InstanciaUnica() {
		log.Print("outra cópia do agente já está em execução")
		return
	}
	// A cópia instalada abre com o sistema e nunca fala com o vendedor: problemas só vão para o
	// log e aparecem no status do CRM.
	cfg, err := garantirConfig(ctx, sistema)
	// A cópia instalada nunca tem pacote ao lado: sem identidade ela foi desconectada e sobrou.
	if errors.Is(err, ativacao.ErrSemPacote) {
		log.Print("agente sem identidade; removendo")
		desinstalar()
		return
	}
	if err != nil {
		log.Print(err)
		return
	}
	executar(ctx, cfg)
}

// instalar é o papel do Setup: ativa com o pacote ao lado dele e instala a cópia permanente.
func instalar(ctx context.Context, sistema string) {
	if _, err := garantirConfig(ctx, sistema); err != nil {
		log.Print(err)
		aviso.Mostrar(mensagemDeErro(err), true)
		return
	}
	if err := instalacao.Instalar(); err != nil {
		log.Print(err)
		aviso.Mostrar("Não foi possível instalar o Aucta Agente: "+err.Error(), true)
		return
	}
	aviso.Mostrar("Aucta Agente instalado e conectado.\n\nEle fica ativo em segundo plano e abre "+
		"sozinho junto com o "+nomeDoSistema(sistema)+". Você já pode simular pelo Aucta.", false)
}

func nomeDoSistema(sistema string) string {
	if sistema == "macos" {
		return "Mac"
	}
	return "Windows"
}

// garantirConfig usa a identidade salva ou ativa este computador com o pacote baixado.
// Um pacote novo (outro token) substitui a identidade atual.
func garantirConfig(ctx context.Context, sistema string) (*config.Config, error) {
	cfg, err := config.Carregar()
	if err != nil {
		return nil, err
	}
	pacote, errPacote := ativacao.LerPacote(pastaDoPrograma())
	if errPacote != nil && !errors.Is(errPacote, ativacao.ErrSemPacote) {
		return nil, errPacote
	}
	if pacote == nil || (cfg != nil && cfg.PacoteHash == pacote.Hash) {
		if cfg == nil {
			return nil, errPacote
		}
		return cfg, nil
	}

	nome, _ := os.Hostname()
	cfg, err = ativacao.Ativar(ctx, api.NovoCliente(urlDaAPI(pacote.APIURL)), pacote, nome, sistema)
	if err != nil {
		return nil, err
	}
	log.Printf("computador ativado (dispositivo %s)", cfg.DispositivoID)
	return cfg, nil
}

func mensagemDeErro(err error) string {
	switch {
	case errors.Is(err, ativacao.ErrSemPacote):
		return "Não encontrei o arquivo " + ativacao.NomeArquivoPacote + ".\n\n" +
			"Extraia o zip baixado no Aucta e abra o programa de dentro da pasta extraída."
	case errors.Is(err, api.ErrPacoteInvalido):
		return "Este pacote já foi usado ou expirou.\n\n" +
			"Baixe um novo em F&I > Conexão do computador, no Aucta."
	default:
		return "Não foi possível conectar ao Aucta: " + err.Error()
	}
}

func urlDaAPI(doPacote string) string {
	if doPacote != "" && os.Getenv("AUCTA_FI_API_URL") == "" {
		return doPacote
	}
	return apiURL
}

func pastaDoPrograma() string {
	exe, err := os.Executable()
	if err != nil {
		return "."
	}
	return filepath.Dir(exe)
}

// No Windows o agente roda sem janela e no macOS a cópia instalada roda pelo launchd: nos dois
// o log vai para a pasta de configuração.
func configurarLog() {
	if runtime.GOOS != "windows" && !instalacao.Instalado() {
		return
	}
	dir, err := config.Diretorio()
	if err != nil {
		return
	}
	caminho := filepath.Join(dir, nomeLog)
	if info, err := os.Stat(caminho); err == nil && info.Size() > tamanhoMaxLog {
		_ = os.Remove(caminho)
	}
	arquivo, err := os.OpenFile(caminho, os.O_CREATE|os.O_APPEND|os.O_WRONLY, 0o600)
	if err == nil {
		log.SetOutput(arquivo)
	}
}

func sistemaSuportado() (string, error) {
	switch runtime.GOOS {
	case "windows":
		return "windows", nil
	case "darwin":
		return "macos", nil
	default:
		return "", fmt.Errorf("sistema não suportado: %s", runtime.GOOS)
	}
}
