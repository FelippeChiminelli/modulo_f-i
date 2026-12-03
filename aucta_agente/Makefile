VERSAO ?= dev
API_URL ?= https://api-crm-modulo-fi.0smdly.easypanel.host
LDFLAGS := -s -w -X main.versao=$(VERSAO) -X main.apiURL=$(API_URL)
PACOTE := ./cmd/aucta-agente

.PHONY: test build windows macos crm

test:
	go vet ./...
	GOOS=windows go vet ./...
	go test ./...

build: windows

# -H windowsgui: roda sem janela de console. O CRM monta o zip do vendedor com este Setup e o
# aucta-config.json (token de ativação).
windows:
	GOOS=windows GOARCH=amd64 go build -trimpath -ldflags "$(LDFLAGS) -H windowsgui" -o dist/AuctaAgente-Setup.exe $(PACOTE)

# macOS ainda não é distribuído pelo CRM (falta assinatura Apple); build só para testes locais.
macos:
	GOOS=darwin GOARCH=arm64 go build -trimpath -ldflags "$(LDFLAGS)" -o dist/aucta-agente-macos-arm64 $(PACOTE)
	GOOS=darwin GOARCH=amd64 go build -trimpath -ldflags "$(LDFLAGS)" -o dist/aucta-agente-macos-amd64 $(PACOTE)

# Disponibiliza o Setup no CRM (crm/public/agente). Esse arquivo vai no deploy da Vercel;
# sem ele o botão de baixar recebe a página do CRM em vez do instalador.
crm: windows
	rm -rf ../crm/public/agente
	mkdir -p ../crm/public/agente
	cp dist/AuctaAgente-Setup.exe ../crm/public/agente/
