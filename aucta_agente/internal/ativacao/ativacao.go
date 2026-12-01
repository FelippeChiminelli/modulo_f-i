// Package ativacao lê o pacote baixado no Aucta (aucta-config.json, ao lado do programa) e
// troca o token de uso único pela identidade deste computador. A chave privada é gerada aqui
// e nunca sai da máquina.
package ativacao

import (
	"context"
	"crypto/ed25519"
	"crypto/rand"
	"crypto/sha256"
	"encoding/base64"
	"encoding/hex"
	"encoding/json"
	"encoding/pem"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"strings"

	"golang.org/x/crypto/ssh"

	"aucta.com.br/agente/internal/api"
	"aucta.com.br/agente/internal/config"
)

const NomeArquivoPacote = "aucta-config.json"

var ErrSemPacote = errors.New("arquivo " + NomeArquivoPacote + " não encontrado ao lado do programa")

type Pacote struct {
	Token  string `json:"token"`
	APIURL string `json:"api_url,omitempty"`
	Hash   string `json:"-"`
}

// LerPacote procura o aucta-config.json na pasta do programa.
func LerPacote(pasta string) (*Pacote, error) {
	dados, err := os.ReadFile(filepath.Join(pasta, NomeArquivoPacote))
	if errors.Is(err, os.ErrNotExist) {
		return nil, ErrSemPacote
	}
	if err != nil {
		return nil, err
	}
	var pacote Pacote
	if err := json.Unmarshal(dados, &pacote); err != nil || pacote.Token == "" {
		return nil, fmt.Errorf("%s inválido; baixe um novo pacote no Aucta", NomeArquivoPacote)
	}
	soma := sha256.Sum256([]byte(pacote.Token))
	pacote.Hash = hex.EncodeToString(soma[:])
	return &pacote, nil
}

// Ativar registra este computador para o vendedor dono do pacote e salva a identidade.
func Ativar(ctx context.Context, cliente *api.Cliente, pacote *Pacote, nome, sistema string) (*config.Config, error) {
	identidade, err := novaIdentidade()
	if err != nil {
		return nil, err
	}
	ativado, err := cliente.Ativar(ctx, api.NovaAtivacao{
		Token:           pacote.Token,
		NomeDispositivo: nome,
		Sistema:         sistema,
		SSHPublicKey:    identidade.publica,
		Segredo:         identidade.segredo,
	})
	if err != nil {
		return nil, err
	}

	cfg := &config.Config{
		DispositivoID: ativado.DispositivoID,
		Segredo:       identidade.segredo,
		Tunel:         ativado.Tunel,
		APIURL:        pacote.APIURL,
		PacoteHash:    pacote.Hash,
	}
	if err := config.SalvarChave(identidade.pemPrivada); err != nil {
		return nil, err
	}
	return cfg, config.Salvar(cfg)
}

type identidade struct {
	pemPrivada []byte
	publica    string
	segredo    string
}

func novaIdentidade() (*identidade, error) {
	publica, privada, err := ed25519.GenerateKey(rand.Reader)
	if err != nil {
		return nil, err
	}
	sshPublica, err := ssh.NewPublicKey(publica)
	if err != nil {
		return nil, err
	}
	bloco, err := ssh.MarshalPrivateKey(privada, "")
	if err != nil {
		return nil, err
	}
	bytesSegredo := make([]byte, 32)
	if _, err := rand.Read(bytesSegredo); err != nil {
		return nil, err
	}
	return &identidade{
		pemPrivada: pem.EncodeToMemory(bloco),
		publica:    strings.TrimSpace(string(ssh.MarshalAuthorizedKey(sshPublica))),
		segredo:    base64.RawURLEncoding.EncodeToString(bytesSegredo),
	}, nil
}
