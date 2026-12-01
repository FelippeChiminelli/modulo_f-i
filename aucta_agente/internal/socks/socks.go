// Package socks implementa o mínimo de SOCKS5 (sem autenticação, só CONNECT) que o
// navegador do rpa_worker usa através do túnel. O DNS é resolvido aqui, na rede da loja.
package socks

import (
	"context"
	"encoding/binary"
	"errors"
	"fmt"
	"io"
	"net"
	"strconv"
	"sync"
	"time"
)

const (
	versao          = 0x05
	semAutenticacao = 0x00
	nenhumMetodo    = 0xFF
	cmdConnect      = 0x01

	atypIPv4    = 0x01
	atypDominio = 0x03
	atypIPv6    = 0x04

	respSucesso         = 0x00
	respNaoPermitido    = 0x02
	respHostInacessivel = 0x04
	respCmdNaoSuportado = 0x07
	respAtypInvalido    = 0x08

	prazoNegociacao = 10 * time.Second
	prazoConexao    = 15 * time.Second
)

type Servidor struct {
	Filtro   Filtro
	Resolver *net.Resolver
	Discador *net.Dialer
}

func NovoServidor(filtro Filtro) *Servidor {
	return &Servidor{
		Filtro:   filtro,
		Resolver: net.DefaultResolver,
		Discador: &net.Dialer{Timeout: prazoConexao},
	}
}

// Atender trata uma conexão vinda do túnel e só retorna quando ela termina.
func (s *Servidor) Atender(conn net.Conn) error {
	defer conn.Close()

	_ = conn.SetDeadline(time.Now().Add(prazoNegociacao))
	if err := negociarMetodo(conn); err != nil {
		return err
	}

	host, porta, err := lerPedido(conn)
	if err != nil {
		return err
	}

	ctx, cancelar := context.WithTimeout(context.Background(), prazoConexao)
	defer cancelar()

	ips, err := s.ipsPermitidos(ctx, host, porta)
	if err != nil {
		responder(conn, respNaoPermitido)
		return err
	}

	destino, err := s.discarPrimeiro(ctx, ips, porta)
	if err != nil {
		responder(conn, respHostInacessivel)
		return err
	}
	defer destino.Close()

	responder(conn, respSucesso)
	_ = conn.SetDeadline(time.Time{})
	encaminhar(conn, destino)
	return nil
}

func negociarMetodo(conn net.Conn) error {
	cabecalho := make([]byte, 2)
	if _, err := io.ReadFull(conn, cabecalho); err != nil {
		return err
	}
	if cabecalho[0] != versao {
		return fmt.Errorf("versão SOCKS não suportada: %d", cabecalho[0])
	}
	metodos := make([]byte, cabecalho[1])
	if _, err := io.ReadFull(conn, metodos); err != nil {
		return err
	}
	for _, m := range metodos {
		if m == semAutenticacao {
			_, err := conn.Write([]byte{versao, semAutenticacao})
			return err
		}
	}
	_, _ = conn.Write([]byte{versao, nenhumMetodo})
	return errors.New("cliente SOCKS não aceita conexão sem autenticação")
}

func lerPedido(conn net.Conn) (string, int, error) {
	cabecalho := make([]byte, 4)
	if _, err := io.ReadFull(conn, cabecalho); err != nil {
		return "", 0, err
	}
	if cabecalho[0] != versao {
		return "", 0, fmt.Errorf("versão SOCKS não suportada: %d", cabecalho[0])
	}

	host, err := lerEndereco(conn, cabecalho[3])
	if err != nil {
		responder(conn, respAtypInvalido)
		return "", 0, err
	}

	bytesPorta := make([]byte, 2)
	if _, err := io.ReadFull(conn, bytesPorta); err != nil {
		return "", 0, err
	}

	if cabecalho[1] != cmdConnect {
		responder(conn, respCmdNaoSuportado)
		return "", 0, fmt.Errorf("comando SOCKS não suportado: %d", cabecalho[1])
	}
	return host, int(binary.BigEndian.Uint16(bytesPorta)), nil
}

func lerEndereco(conn net.Conn, atyp byte) (string, error) {
	switch atyp {
	case atypIPv4, atypIPv6:
		tamanho := net.IPv4len
		if atyp == atypIPv6 {
			tamanho = net.IPv6len
		}
		ip := make([]byte, tamanho)
		if _, err := io.ReadFull(conn, ip); err != nil {
			return "", err
		}
		return net.IP(ip).String(), nil
	case atypDominio:
		tamanho := make([]byte, 1)
		if _, err := io.ReadFull(conn, tamanho); err != nil {
			return "", err
		}
		dominio := make([]byte, tamanho[0])
		if _, err := io.ReadFull(conn, dominio); err != nil {
			return "", err
		}
		return string(dominio), nil
	default:
		return "", fmt.Errorf("tipo de endereço SOCKS inválido: %d", atyp)
	}
}

// ipsPermitidos resolve uma única vez e devolve só os IPs que passam no filtro; são esses
// IPs que serão discados, então não há brecha para DNS rebinding.
func (s *Servidor) ipsPermitidos(ctx context.Context, host string, porta int) ([]net.IP, error) {
	candidatos := []net.IP{net.ParseIP(host)}
	if candidatos[0] == nil {
		enderecos, err := s.Resolver.LookupIPAddr(ctx, host)
		if err != nil {
			return nil, err
		}
		candidatos = candidatos[:0]
		for _, e := range enderecos {
			candidatos = append(candidatos, e.IP)
		}
	}
	var permitidos []net.IP
	for _, ip := range candidatos {
		if s.Filtro(ip, porta) == nil {
			permitidos = append(permitidos, ip)
		}
	}
	if len(permitidos) == 0 {
		return nil, fmt.Errorf("%w: %s:%d", ErrDestinoBloqueado, host, porta)
	}
	return permitidos, nil
}

func (s *Servidor) discarPrimeiro(ctx context.Context, ips []net.IP, porta int) (net.Conn, error) {
	var ultimoErro error
	for _, ip := range ips {
		conn, err := s.Discador.DialContext(ctx, "tcp", net.JoinHostPort(ip.String(), strconv.Itoa(porta)))
		if err == nil {
			return conn, nil
		}
		ultimoErro = err
	}
	return nil, ultimoErro
}

func responder(conn net.Conn, codigo byte) {
	_, _ = conn.Write([]byte{versao, codigo, 0x00, atypIPv4, 0, 0, 0, 0, 0, 0})
}

func encaminhar(a, b net.Conn) {
	var wg sync.WaitGroup
	copiar := func(destino, origem net.Conn) {
		defer wg.Done()
		_, _ = io.Copy(destino, origem)
		if tcp, ok := destino.(interface{ CloseWrite() error }); ok {
			_ = tcp.CloseWrite()
		} else {
			_ = destino.Close()
		}
	}
	wg.Add(2)
	go copiar(a, b)
	go copiar(b, a)
	wg.Wait()
}
