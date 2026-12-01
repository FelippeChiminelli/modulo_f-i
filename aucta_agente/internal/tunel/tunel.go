// Package tunel mantém a conexão SSH com o gateway e atende, pelo proxy SOCKS embutido,
// as conexões que o rpa_worker abre na porta remota reservada a este dispositivo.
package tunel

import (
	"context"
	"errors"
	"fmt"
	"log"
	"net"
	"strconv"
	"time"

	"golang.org/x/crypto/ssh"

	"aucta.com.br/agente/internal/config"
	"aucta.com.br/agente/internal/socks"
)

const (
	intervaloKeepalive = 30 * time.Second
	esperaMinima       = time.Second
	esperaMaxima       = time.Minute
	conexaoEstavel     = time.Minute
)

var ErrHostDesconhecido = errors.New("fingerprint do gateway não confere")

// Manter reconecta com espera crescente até o contexto ser cancelado.
func Manter(ctx context.Context, cfg config.Tunel, chave ssh.Signer, proxy *socks.Servidor) {
	espera := esperaMinima
	for ctx.Err() == nil {
		inicio := time.Now()
		err := conectarEAtender(ctx, cfg, chave, proxy)
		if ctx.Err() != nil {
			return
		}
		if time.Since(inicio) > conexaoEstavel {
			espera = esperaMinima
		}
		log.Printf("túnel caiu: %v; nova tentativa em %s", err, espera)

		select {
		case <-ctx.Done():
			return
		case <-time.After(espera):
		}
		espera = min(espera*2, esperaMaxima)
	}
}

func conectarEAtender(ctx context.Context, cfg config.Tunel, chave ssh.Signer, proxy *socks.Servidor) error {
	cliente, err := ssh.Dial("tcp", net.JoinHostPort(cfg.Host, strconv.Itoa(cfg.Porta)), &ssh.ClientConfig{
		User:              cfg.Usuario,
		Auth:              []ssh.AuthMethod{ssh.PublicKeys(chave)},
		HostKeyCallback:   fixarHost(cfg.HostFingerprint),
		HostKeyAlgorithms: []string{ssh.KeyAlgoED25519},
		Timeout:           15 * time.Second,
	})
	if err != nil {
		return err
	}
	defer cliente.Close()

	ouvinte, err := cliente.Listen("tcp", fmt.Sprintf("127.0.0.1:%d", cfg.PortaRemota))
	if err != nil {
		return fmt.Errorf("gateway recusou a porta remota %d: %w", cfg.PortaRemota, err)
	}
	defer ouvinte.Close()
	log.Printf("túnel ativo em %s (porta remota %d)", cfg.Host, cfg.PortaRemota)

	ctxConexao, cancelar := context.WithCancel(ctx)
	defer cancelar()
	go manterVivo(ctxConexao, cliente)
	go func() {
		<-ctxConexao.Done()
		cliente.Close()
	}()

	for {
		conn, err := ouvinte.Accept()
		if err != nil {
			return err
		}
		go func() {
			if err := proxy.Atender(conn); err != nil {
				log.Printf("conexão recusada: %v", err)
			}
		}()
	}
}

func fixarHost(fingerprintEsperado string) ssh.HostKeyCallback {
	return func(_ string, _ net.Addr, chave ssh.PublicKey) error {
		if ssh.FingerprintSHA256(chave) != fingerprintEsperado {
			return ErrHostDesconhecido
		}
		return nil
	}
}

func manterVivo(ctx context.Context, cliente *ssh.Client) {
	ticker := time.NewTicker(intervaloKeepalive)
	defer ticker.Stop()
	for {
		select {
		case <-ctx.Done():
			return
		case <-ticker.C:
			if _, _, err := cliente.SendRequest("keepalive@openssh.com", true, nil); err != nil {
				cliente.Close()
				return
			}
		}
	}
}
