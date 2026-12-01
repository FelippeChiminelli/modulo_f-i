// Package config guarda a identidade do agente na pasta de configuração do usuário,
// com permissão restrita ao dono.
package config

import (
	"encoding/json"
	"errors"
	"os"
	"path/filepath"

	"golang.org/x/crypto/ssh"
)

const (
	nomePasta   = "AuctaAgente"
	nomeConfig  = "config.json"
	nomeChave   = "chave_ssh"
	permArquivo = 0o600
	permPasta   = 0o700
)

type Tunel struct {
	Host            string `json:"host"`
	Porta           int    `json:"porta"`
	Usuario         string `json:"usuario"`
	HostFingerprint string `json:"host_fingerprint"`
	PortaRemota     int    `json:"porta_remota"`
}

type Config struct {
	DispositivoID string `json:"dispositivo_id"`
	Segredo       string `json:"segredo"`
	Tunel         Tunel  `json:"tunel"`
	// APIURL vem do pacote baixado; vazio usa o endereço embutido no build.
	APIURL string `json:"api_url,omitempty"`
	// PacoteHash identifica o pacote já ativado, para reinstalar sem gastar outro token.
	PacoteHash string `json:"pacote_hash,omitempty"`
}

func Diretorio() (string, error) {
	base, err := os.UserConfigDir()
	if err != nil {
		return "", err
	}
	dir := filepath.Join(base, nomePasta)
	return dir, os.MkdirAll(dir, permPasta)
}

// Carregar devolve nil sem erro quando o agente ainda não foi pareado.
func Carregar() (*Config, error) {
	dir, err := Diretorio()
	if err != nil {
		return nil, err
	}
	dados, err := os.ReadFile(filepath.Join(dir, nomeConfig))
	if errors.Is(err, os.ErrNotExist) {
		return nil, nil
	}
	if err != nil {
		return nil, err
	}
	var cfg Config
	if err := json.Unmarshal(dados, &cfg); err != nil {
		return nil, err
	}
	return &cfg, nil
}

func Salvar(cfg *Config) error {
	dados, err := json.MarshalIndent(cfg, "", "  ")
	if err != nil {
		return err
	}
	return gravar(nomeConfig, dados)
}

func SalvarChave(pemPrivada []byte) error {
	return gravar(nomeChave, pemPrivada)
}

func CarregarChave() (ssh.Signer, error) {
	dir, err := Diretorio()
	if err != nil {
		return nil, err
	}
	dados, err := os.ReadFile(filepath.Join(dir, nomeChave))
	if err != nil {
		return nil, err
	}
	return ssh.ParsePrivateKey(dados)
}

// Apagar remove a identidade; o computador precisa de um novo pacote do Aucta.
func Apagar() error {
	dir, err := Diretorio()
	if err != nil {
		return err
	}
	for _, nome := range []string{nomeConfig, nomeChave} {
		if err := os.Remove(filepath.Join(dir, nome)); err != nil && !errors.Is(err, os.ErrNotExist) {
			return err
		}
	}
	return nil
}

func gravar(nome string, dados []byte) error {
	dir, err := Diretorio()
	if err != nil {
		return err
	}
	temporario := filepath.Join(dir, nome+".tmp")
	if err := os.WriteFile(temporario, dados, permArquivo); err != nil {
		return err
	}
	return os.Rename(temporario, filepath.Join(dir, nome))
}
