package socks

import (
	"bytes"
	"encoding/binary"
	"io"
	"net"
	"testing"
	"time"
)

func iniciarEco(t *testing.T) *net.TCPAddr {
	t.Helper()
	ouvinte, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { ouvinte.Close() })
	go func() {
		for {
			conn, err := ouvinte.Accept()
			if err != nil {
				return
			}
			go func() { defer conn.Close(); _, _ = io.Copy(conn, conn) }()
		}
	}()
	return ouvinte.Addr().(*net.TCPAddr)
}

// conectar faz a negociação SOCKS5 do lado do cliente e devolve o código de resposta.
func conectar(t *testing.T, servidor *Servidor, pedido []byte) (net.Conn, byte) {
	t.Helper()
	cliente, lado := net.Pipe()
	go func() { _ = servidor.Atender(lado) }()
	_ = cliente.SetDeadline(time.Now().Add(5 * time.Second))

	if _, err := cliente.Write([]byte{0x05, 0x01, 0x00}); err != nil {
		t.Fatal(err)
	}
	metodo := make([]byte, 2)
	if _, err := io.ReadFull(cliente, metodo); err != nil || metodo[1] != 0x00 {
		t.Fatalf("negociação de método falhou: %v %v", metodo, err)
	}
	if _, err := cliente.Write(pedido); err != nil {
		t.Fatal(err)
	}
	resposta := make([]byte, 10)
	if _, err := io.ReadFull(cliente, resposta); err != nil {
		t.Fatal(err)
	}
	return cliente, resposta[1]
}

func pedidoIPv4(ip net.IP, porta int) []byte {
	pedido := append([]byte{0x05, 0x01, 0x00, 0x01}, ip.To4()...)
	return binary.BigEndian.AppendUint16(pedido, uint16(porta))
}

func pedidoDominio(dominio string, porta int) []byte {
	pedido := append([]byte{0x05, 0x01, 0x00, 0x03, byte(len(dominio))}, dominio...)
	return binary.BigEndian.AppendUint16(pedido, uint16(porta))
}

func permitirTudo(net.IP, int) error { return nil }

func TestConnectEncaminhaDados(t *testing.T) {
	eco := iniciarEco(t)
	cliente, codigo := conectar(t, NovoServidor(permitirTudo), pedidoIPv4(eco.IP, eco.Port))
	defer cliente.Close()
	if codigo != respSucesso {
		t.Fatalf("esperava sucesso, veio %d", codigo)
	}

	mensagem := []byte("simulacao BV")
	if _, err := cliente.Write(mensagem); err != nil {
		t.Fatal(err)
	}
	recebido := make([]byte, len(mensagem))
	if _, err := io.ReadFull(cliente, recebido); err != nil {
		t.Fatal(err)
	}
	if !bytes.Equal(recebido, mensagem) {
		t.Fatalf("eco diferente: %q", recebido)
	}
}

func TestDominioResolvidoNoAgente(t *testing.T) {
	eco := iniciarEco(t)
	cliente, codigo := conectar(t, NovoServidor(permitirTudo), pedidoDominio("localhost", eco.Port))
	defer cliente.Close()
	if codigo != respSucesso {
		t.Fatalf("esperava sucesso, veio %d", codigo)
	}
}

func TestFiltroPadraoBloqueiaRedeDaLoja(t *testing.T) {
	eco := iniciarEco(t)
	servidor := NovoServidor(DestinoPublicoWeb)

	for nome, pedido := range map[string][]byte{
		"loopback":      pedidoIPv4(eco.IP, eco.Port),
		"rede interna":  pedidoIPv4(net.ParseIP("192.168.0.1"), 443),
		"dominio local": pedidoDominio("localhost", 443),
		"porta nao web": pedidoIPv4(net.ParseIP("8.8.8.8"), 22),
	} {
		t.Run(nome, func(t *testing.T) {
			cliente, codigo := conectar(t, servidor, pedido)
			defer cliente.Close()
			if codigo != respNaoPermitido {
				t.Fatalf("esperava bloqueio, veio %d", codigo)
			}
		})
	}
}

func TestRecusaComandoDiferenteDeConnect(t *testing.T) {
	pedido := pedidoIPv4(net.ParseIP("8.8.8.8"), 443)
	pedido[1] = 0x02
	cliente, codigo := conectar(t, NovoServidor(permitirTudo), pedido)
	defer cliente.Close()
	if codigo != respCmdNaoSuportado {
		t.Fatalf("esperava comando não suportado, veio %d", codigo)
	}
}

func TestDestinoPublicoWeb(t *testing.T) {
	casos := []struct {
		ip     string
		porta  int
		aceita bool
	}{
		{"200.155.10.20", 443, true},
		{"200.155.10.20", 80, true},
		{"200.155.10.20", 8080, false},
		{"10.1.2.3", 443, false},
		{"172.20.0.5", 443, false},
		{"100.64.1.1", 443, false},
		{"169.254.169.254", 80, false},
		{"0.0.0.0", 443, false},
		{"::1", 443, false},
		{"fd00::1", 443, false},
		{"2804:14c::1", 443, true},
	}
	for _, c := range casos {
		aceita := DestinoPublicoWeb(net.ParseIP(c.ip), c.porta) == nil
		if aceita != c.aceita {
			t.Errorf("%s:%d aceito=%v, esperado %v", c.ip, c.porta, aceita, c.aceita)
		}
	}
}
