package socks

import (
	"errors"
	"net"
)

// Filtro decide se o agente aceita abrir conexão para o destino pedido pelo servidor.
type Filtro func(ip net.IP, porta int) error

var ErrDestinoBloqueado = errors.New("destino bloqueado pelo agente")

var redesPrivadas = mustParseCIDRs(
	"10.0.0.0/8",
	"172.16.0.0/12",
	"192.168.0.0/16",
	"100.64.0.0/10",
	"169.254.0.0/16",
	"127.0.0.0/8",
	"0.0.0.0/8",
	"fc00::/7",
	"fe80::/10",
	"::1/128",
)

// DestinoPublicoWeb impede que o túnel seja usado para alcançar a rede interna da loja.
func DestinoPublicoWeb(ip net.IP, porta int) error {
	if porta != 443 && porta != 80 {
		return ErrDestinoBloqueado
	}
	if ip.IsUnspecified() || ip.IsMulticast() {
		return ErrDestinoBloqueado
	}
	for _, rede := range redesPrivadas {
		if rede.Contains(ip) {
			return ErrDestinoBloqueado
		}
	}
	return nil
}

func mustParseCIDRs(cidrs ...string) []*net.IPNet {
	redes := make([]*net.IPNet, 0, len(cidrs))
	for _, cidr := range cidrs {
		_, rede, err := net.ParseCIDR(cidr)
		if err != nil {
			panic(err)
		}
		redes = append(redes, rede)
	}
	return redes
}
