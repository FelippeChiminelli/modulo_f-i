// Package api conversa com o api_fi (rotas /agente).
package api

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"strings"
	"time"

	"aucta.com.br/agente/internal/config"
)

var (
	ErrNaoAutorizado  = errors.New("dispositivo revogado ou desconhecido")
	ErrPacoteInvalido = errors.New("pacote do Aucta Agente já usado ou expirado")
)

type NovaAtivacao struct {
	Token           string `json:"token"`
	NomeDispositivo string `json:"nome_dispositivo"`
	Sistema         string `json:"sistema"`
	SSHPublicKey    string `json:"ssh_public_key"`
	Segredo         string `json:"segredo"`
}

type DispositivoAtivado struct {
	DispositivoID string       `json:"dispositivo_id"`
	Tunel         config.Tunel `json:"tunel"`
}

type Cliente struct {
	baseURL string
	http    *http.Client
}

func NovoCliente(baseURL string) *Cliente {
	return &Cliente{
		baseURL: strings.TrimRight(baseURL, "/"),
		http:    &http.Client{Timeout: 20 * time.Second},
	}
}

func (c *Cliente) Ativar(ctx context.Context, pedido NovaAtivacao) (*DispositivoAtivado, error) {
	var resposta DispositivoAtivado
	err := c.chamar(ctx, http.MethodPost, "/agente/ativacoes", "", pedido, &resposta)
	return &resposta, err
}

func (c *Cliente) EnviarSinal(ctx context.Context, dispositivoID, segredo, versao string) (*config.Tunel, error) {
	var resposta config.Tunel
	corpo := map[string]string{"versao_agente": versao}
	err := c.chamar(ctx, http.MethodPost, "/agente/dispositivos/"+dispositivoID+"/sinal", segredo, corpo, &resposta)
	return &resposta, err
}

func (c *Cliente) chamar(ctx context.Context, metodo, caminho, segredo string, corpo, destino any) error {
	var leitor io.Reader
	if corpo != nil {
		dados, err := json.Marshal(corpo)
		if err != nil {
			return err
		}
		leitor = bytes.NewReader(dados)
	}

	req, err := http.NewRequestWithContext(ctx, metodo, c.baseURL+caminho, leitor)
	if err != nil {
		return err
	}
	req.Header.Set("Content-Type", "application/json")
	if segredo != "" {
		req.Header.Set("X-Agente-Segredo", segredo)
	}

	resp, err := c.http.Do(req)
	if err != nil {
		return err
	}
	defer resp.Body.Close()

	switch {
	case resp.StatusCode == http.StatusUnauthorized:
		return ErrNaoAutorizado
	case resp.StatusCode == http.StatusGone:
		return ErrPacoteInvalido
	case resp.StatusCode >= 300:
		detalhe, _ := io.ReadAll(io.LimitReader(resp.Body, 512))
		return fmt.Errorf("api_fi respondeu %d: %s", resp.StatusCode, detalhe)
	}
	return json.NewDecoder(resp.Body).Decode(destino)
}
