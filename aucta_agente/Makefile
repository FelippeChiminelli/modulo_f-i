VERSAO ?= dev
API_URL ?= https://api-crm-modulo-fi.0smdly.easypanel.host
LDFLAGS := -s -w -X main.versao=$(VERSAO) -X main.apiURL=$(API_URL)
PACOTE := ./cmd/aucta-agente

.PHONY: test build windows macos crm

test:
	go vet ./...
	GOOS=windows go vet ./...
	GOOS=darwin go vet ./...
	go test ./...

build: windows macos

# -H windowsgui: roda sem janela de console. O CRM monta o zip do vendedor com o Setup do
# sistema escolhido e o aucta-config.json (token de ativação).
windows:
	GOOS=windows GOARCH=amd64 go build -trimpath -ldflags "$(LDFLAGS) -H windowsgui" -o dist/AuctaAgente-Setup.exe $(PACOTE)

# Binário universal (Apple Silicon + Intel). Sem assinatura Apple: o vendedor libera em
# Ajustes > Privacidade e Segurança na primeira abertura. lipo exige rodar o build num Mac.
macos:
	GOOS=darwin GOARCH=arm64 go build -trimpath -ldflags "$(LDFLAGS)" -o dist/aucta-agente-macos-arm64 $(PACOTE)
	GOOS=darwin GOARCH=amd64 go build -trimpath -ldflags "$(LDFLAGS)" -o dist/aucta-agente-macos-amd64 $(PACOTE)
	lipo -create -output dist/AuctaAgente-Setup dist/aucta-agente-macos-arm64 dist/aucta-agente-macos-amd64
	rm dist/aucta-agente-macos-arm64 dist/aucta-agente-macos-amd64

# Disponibiliza os Setups no CRM (crm/public/agente). Esses arquivos vão no deploy da Vercel;
# sem eles o botão de baixar recebe a página do CRM em vez do instalador.
crm: windows macos
	rm -rf ../crm/public/agente
	mkdir -p ../crm/public/agente
	cp dist/AuctaAgente-Setup.exe dist/AuctaAgente-Setup ../crm/public/agente/
