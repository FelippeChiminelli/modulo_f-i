package ativacao

import (
	"errors"
	"os"
	"path/filepath"
	"testing"
)

func TestLerPacoteCalculaHashIgualAoBanco(t *testing.T) {
	pasta := t.TempDir()
	conteudo := `{"token":"abc","api_url":"http://localhost:8000"}`
	if err := os.WriteFile(filepath.Join(pasta, NomeArquivoPacote), []byte(conteudo), 0o600); err != nil {
		t.Fatal(err)
	}

	pacote, err := LerPacote(pasta)
	if err != nil {
		t.Fatal(err)
	}
	// sha256("abc") em hex, o mesmo de encode(sha256(...), 'hex') no Postgres e hash_segredo no api_fi.
	const esperado = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
	if pacote.Hash != esperado || pacote.APIURL != "http://localhost:8000" {
		t.Fatalf("pacote inesperado: %+v", pacote)
	}
}

func TestLerPacoteSemArquivoOuSemToken(t *testing.T) {
	pasta := t.TempDir()
	if _, err := LerPacote(pasta); !errors.Is(err, ErrSemPacote) {
		t.Fatalf("esperava ErrSemPacote, veio %v", err)
	}
	if err := os.WriteFile(filepath.Join(pasta, NomeArquivoPacote), []byte(`{}`), 0o600); err != nil {
		t.Fatal(err)
	}
	if _, err := LerPacote(pasta); err == nil {
		t.Fatal("esperava erro para pacote sem token")
	}
}
