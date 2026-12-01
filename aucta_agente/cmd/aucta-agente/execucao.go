package main

import (
	"context"
	"errors"
	"log"
	"time"

	"aucta.com.br/agente/internal/api"
	"aucta.com.br/agente/internal/config"
	"aucta.com.br/agente/internal/socks"
	"aucta.com.br/agente/internal/tunel"
)

const (
	intervaloSinal = time.Minute
	esperaErro     = 10 * time.Second
)

var errConfigMudou = errors.New("configuração do túnel mudou")

// executar mantém túnel e sinal de vida até o processo encerrar ou o computador ser desconectado.
func executar(ctx context.Context, cfg *config.Config) {
	cliente := api.NovoCliente(urlDaAPI(cfg.APIURL))
	for ctx.Err() == nil {
		err := conectar(ctx, cliente, cfg)
		if errors.Is(err, api.ErrNaoAutorizado) {
			log.Print("este computador foi desconectado no Aucta; baixe um novo pacote para reconectar")
			apagarSeAindaForEste(cfg)
			return
		}
		if err != nil && !errors.Is(err, errConfigMudou) && ctx.Err() == nil {
			log.Printf("erro: %v", err)
			esperar(ctx, esperaErro)
		}
	}
}

func conectar(ctx context.Context, cliente *api.Cliente, cfg *config.Config) error {
	chave, err := config.CarregarChave()
	if err != nil {
		return err
	}

	ctxTunel, pararTunel := context.WithCancel(ctx)
	defer pararTunel()
	go tunel.Manter(ctxTunel, cfg.Tunel, chave, socks.NovoServidor(socks.DestinoPublicoWeb))

	ticker := time.NewTicker(intervaloSinal)
	defer ticker.Stop()
	for {
		atual, err := cliente.EnviarSinal(ctx, cfg.DispositivoID, cfg.Segredo, versao)
		switch {
		case errors.Is(err, api.ErrNaoAutorizado):
			return err
		case err != nil:
			log.Printf("sinal de vida falhou: %v", err)
		case *atual != cfg.Tunel:
			cfg.Tunel = *atual
			if err := config.Salvar(cfg); err != nil {
				return err
			}
			return errConfigMudou
		}

		select {
		case <-ctx.Done():
			return ctx.Err()
		case <-ticker.C:
		}
	}
}

// Um Setup novo pode ter ativado outro dispositivo enquanto este rodava; não apaga o dele.
func apagarSeAindaForEste(cfg *config.Config) {
	atual, err := config.Carregar()
	if err == nil && atual != nil && atual.DispositivoID == cfg.DispositivoID {
		if err := config.Apagar(); err != nil {
			log.Printf("não foi possível apagar a configuração: %v", err)
		}
	}
}

func esperar(ctx context.Context, duracao time.Duration) {
	select {
	case <-ctx.Done():
	case <-time.After(duracao):
	}
}
